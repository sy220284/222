"""Read-only model and prediction ledgers."""
from contextlib import closing
from . import evaluation

ACTIONS=frozenset(["models","predictions","prediction-review"])

def execute(workspace,name,args):
    if name not in ACTIONS:raise ValueError("未知领域操作")
    a=dict(args);basis=a.pop("basis","hfq")
    if name=="models":
        from .model_registry import catalog
        return catalog(workspace.root)
    if name=="predictions":
        with closing(evaluation.connect(workspace.ledger)) as db:return {"records":evaluation.list_predictions(db),"statistics":evaluation.statistics(db)}
    if name=="prediction-review":
        with closing(evaluation.connect(workspace.ledger)) as db:return evaluation.review_outcomes(db,a.get("limit",100))
    raise RuntimeError("领域操作缺少实现")
