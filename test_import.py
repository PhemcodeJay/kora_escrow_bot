from handlers.telegram import cmd_router, flow_router


def test_telegram_routers_import():
    assert cmd_router.name == "kora-commands"
    assert flow_router.name == "kora-flows"
