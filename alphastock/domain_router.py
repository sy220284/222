"""One explicit registry for non-local domain operations."""
from . import data_service,fundamental_service,model_cost_service,ledger_service,market_service,external_service,model_research_service

DOMAINS=(data_service,fundamental_service,model_cost_service,ledger_service,market_service,external_service,model_research_service,)
ROUTES={}
for domain in DOMAINS:
    for name in domain.ACTIONS:
        if name in ROUTES:raise RuntimeError("领域操作重复："+name)
        ROUTES[name]=domain.execute

def execute(workspace,name,args):
    if name not in ROUTES:raise ValueError("未知工作台操作")
    return ROUTES[name](workspace,name,args)
