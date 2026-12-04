import sys
sys.path.insert(0, r"c:\Users\Phemcode\Desktop\escrow")
from handlers.telegram import cmd_router, flow_router
print("Import successful")
print(type(cmd_router), type(flow_router))
