"""Explicit external integrations and simulated portfolio review."""


ACTIONS=frozenset(["portfolio-review","vibe","alphasift","deepseek-text","fingpt"])

def execute(workspace,name,args):
    if name not in ACTIONS:raise ValueError("未知领域操作")
    a=dict(args);basis=a.pop("basis","hfq")
    if name=="portfolio-review":
        from .portfolio_review import from_run
        return from_run(workspace.path,a.get("id"),a.get("task_id"))
    if name=="vibe":
        from .vibe import query
        return query(a["tool"],a.get("arguments",{}))
    if name=="alphasift":
        from .integrations import alphasift_screen
        return alphasift_screen(a.get("strategy","balanced_alpha"),a.get("limit",20))
    if name=="deepseek-text":
        from .deepseek import sentiment
        return sentiment(a["texts"],a.get("mode",workspace.config["deepseek_mode"]))
    if name=="fingpt":
        if not workspace.config["model_dir"]:raise ValueError("启动时尚未配置已获授权的本地模型")
        return workspace.model_center.fingpt(a["texts"])
    raise RuntimeError("领域操作缺少实现")
