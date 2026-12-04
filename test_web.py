import asyncio
import re
import threading
from datetime import datetime, timezone

import pytest
from werkzeug.security import check_password_hash, generate_password_hash

from web import create_web_app


class FakeDatabase:
    def __init__(self):
        self.users = {}
        self.next_id = 1
        self.deals = {}
        self.next_deal_id = 1

    async def get_web_user(self, user_id):
        return self.users.get(user_id)

    async def get_web_user_by_email(self, email):
        return next((user for user in self.users.values() if user["email"] == email), None)

    async def create_web_user(self, email, password_hash, role):
        if await self.get_web_user_by_email(email):
            return None
        user = {
            "id": self.next_id,
            "email": email,
            "password_hash": password_hash,
            "role": role,
        }
        self.users[self.next_id] = user
        self.next_id += 1
        return user

    async def list_web_deals(self, user_id, is_admin):
        return [
            self._deal_view(deal)
            for deal in self.deals.values()
            if is_admin or deal["seller_id"] == user_id or deal["buyer_id"] == user_id
        ]

    def _deal_view(self, deal):
        row = dict(deal)
        row["seller_email"] = self.users[deal["seller_id"]]["email"]
        row["buyer_account_email"] = (
            self.users[deal["buyer_id"]]["email"] if deal["buyer_id"] else None
        )
        return row

    async def create_web_deal(
        self, seller_id, buyer_email, amount, description, milestones, token_hash
    ):
        deal_id = self.next_deal_id
        self.next_deal_id += 1
        self.deals[deal_id] = {
            "id": deal_id,
            "seller_id": seller_id,
            "buyer_id": None,
            "buyer_email": buyer_email,
            "amount_usdt": amount,
            "description": description,
            "status": "INVITED",
            "invite_token_hash": token_hash,
            "created_at": datetime.now(timezone.utc),
        }
        self.milestones = getattr(self, "milestones", {})
        self.milestones[deal_id] = [
            {
                "id": position,
                "position": position,
                "title": title,
                "amount_usdt": part,
                "status": "PENDING",
            }
            for position, (title, part) in enumerate(milestones, start=1)
        ]
        return deal_id

    async def get_web_deal(self, deal_id, user_id, is_admin):
        deal = self.deals.get(deal_id)
        if deal is None or not (
            is_admin or deal["seller_id"] == user_id or deal["buyer_id"] == user_id
        ):
            return None
        return self._deal_view(deal)

    async def get_web_deal_by_invite(self, deal_id, token_hash):
        deal = self.deals.get(deal_id)
        if deal is None or deal["invite_token_hash"] != token_hash:
            return None
        return self._deal_view(deal)

    async def list_web_milestones(self, deal_id):
        return self.milestones[deal_id]

    async def accept_web_deal(self, deal_id, user_id, token_hash):
        deal = self.deals.get(deal_id)
        if deal is None or deal["invite_token_hash"] != token_hash:
            return "forbidden"
        deal["buyer_id"] = user_id
        deal["invite_token_hash"] = None
        deal["status"] = "ACTIVE"
        return "accepted"


@pytest.fixture
def web_client():
    database = FakeDatabase()
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever)
    thread.start()
    app = create_web_app(
        lambda: database,
        lambda: loop,
        secret_key="test-session-secret-key-that-is-at-least-32-characters",
        secure_cookie=False,
    )
    app.testing = True
    try:
        with app.test_client() as client:
            yield client, database
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join()
        loop.close()


def _csrf_token(response):
    match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
    assert match
    return match.group(1).decode()


def test_registration_requires_csrf_and_creates_customer(web_client):
    client, database = web_client
    page = client.get("/register")
    assert page.status_code == 200
    rejected = client.post(
        "/register",
        data={"email": "buyer@example.com", "password": "a-long-enough-password"},
    )
    assert rejected.status_code == 400

    page = client.get("/register")
    response = client.post(
        "/register",
        data={
            "csrf_token": _csrf_token(page),
            "email": "buyer@example.com",
            "password": "a-long-enough-password",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    user = database.users[1]
    assert user["role"] == "customer"
    assert check_password_hash(user["password_hash"], "a-long-enough-password")
    assert b"Deal dashboard" in response.data


def test_login_rejects_external_redirect(web_client):
    client, database = web_client
    user_id = asyncio.run(
        database.create_web_user("seller@example.com", "unused", "customer")
    )["id"]
    database.users[user_id]["password_hash"] = generate_password_hash(
        "another-long-password"
    )
    page = client.get("/login?next=//attacker.example")
    response = client.post(
        "/login?next=//attacker.example",
        data={
            "csrf_token": _csrf_token(page),
            "email": "seller@example.com",
            "password": "another-long-password",
        },
    )
    assert response.status_code == 302
    assert response.headers["Location"] == "/"


def test_private_invitation_acceptance_is_single_use(web_client):
    client, database = web_client
    page = client.get("/register")
    client.post(
        "/register",
        data={
            "csrf_token": _csrf_token(page),
            "email": "seller@example.com",
            "password": "seller-long-password",
        },
    )
    page = client.get("/")
    response = client.post(
        "/deals",
        data={
            "csrf_token": _csrf_token(page),
            "buyer_email": "contact-only@example.com",
            "amount_usdt": "12.5",
            "description": "A test deal",
            "milestone_title": ["First delivery", "Final delivery"],
            "milestone_amount": ["5", "7.5"],
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    match = re.search(rb'id="invite-link" type="text" value="([^"]+)"', response.data)
    assert match
    invite_path = match.group(1).decode()

    client.post(
        "/logout",
        data={"csrf_token": _csrf_token(response)},
        follow_redirects=True,
    )
    page = client.get("/register")
    client.post(
        "/register",
        data={
            "csrf_token": _csrf_token(page),
            "email": "actual-recipient@example.net",
            "password": "recipient-long-password",
        },
    )
    invitation = client.get(invite_path)
    assert invitation.status_code == 200
    assert b"Final delivery" in invitation.data
    accepted = client.post(
        invite_path + "/accept",
        data={"csrf_token": _csrf_token(invitation)},
        follow_redirects=True,
    )
    assert accepted.status_code == 200
    assert database.deals[1]["buyer_id"] == 2
    assert b"actual-recipient@example.net" in accepted.data
    assert client.get(invite_path).status_code == 404
