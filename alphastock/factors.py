"""Bounded causal factor expressions and purged train/test factor research.
No eval, exec, dynamic imports, attributes or negative shift.
"""
import ast
from math import isfinite
from statistics import mean,pstdev
from .learning import _corr

FIELDS={"open","high","low","close","volume","amount"}
FUNCTIONS={"lag","mean","std","min","max","return","abs"}
# 'return' is a Python keyword, expose rate instead.
FUNCTIONS.remove("return");FUNCTIONS.add("rate")

def compute(series,expression):
    if not isinstance(expression,str) or len(expression)>500: raise ValueError("表达式长度无效")
    tree=ast.parse(expression,mode="eval")
    if len(list(ast.walk(tree)))>80: raise ValueError("表达式复杂度超限")
    n=len(series.bars)
    def vector(v):
        return [v]*n
    def apply(node):
        if isinstance(node,ast.Constant) and type(node.value) in (int,float) and isfinite(node.value):
            return vector(float(node.value))
        if isinstance(node,ast.Name) and node.id in FIELDS: return [getattr(b,node.id) for b in series.bars]
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
            return [None if x is None else -x if isinstance(node.op,ast.USub) else x for x in apply(node.operand)]
        if isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Add,ast.Sub,ast.Mult,ast.Div)):
            a,b=apply(node.left),apply(node.right)
            def f(x,y):
                if x is None or y is None:return None
                if isinstance(node.op,ast.Add): z=x+y
                elif isinstance(node.op,ast.Sub): z=x-y
                elif isinstance(node.op,ast.Mult): z=x*y
                elif y==0:return None
                else:z=x/y
                return z if isfinite(z) else None
            return [f(x,y) for x,y in zip(a,b)]
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in FUNCTIONS and not node.keywords:
            name=node.func.id
            if name=="abs" and len(node.args)==1:return [None if x is None else abs(x) for x in apply(node.args[0])]
            if len(node.args)!=2 or not isinstance(node.args[1],ast.Constant) or type(node.args[1].value) is not int or not 1<=node.args[1].value<=500:
                raise ValueError("窗口/滞后必须为1—500的正整数")
            x=apply(node.args[0]);w=node.args[1].value
            if name=="lag":return [None if i<w else x[i-w] for i in range(n)]
            if name=="rate":return [None if i<w or x[i] is None or x[i-w] in (None,0) else x[i]/x[i-w]-1 for i in range(n)]
            funcs={"mean":mean,"std":pstdev,"min":min,"max":max}
            if name not in funcs:raise ValueError("函数参数无效")
            out=[]
            for i in range(n):
                window=x[max(0,i-w+1):i+1]
                out.append(funcs[name](window) if len(window)==w and None not in window else None)
            return out
        raise ValueError("因子语法或字段不受支持")
    return apply(tree.body)

def experiment(universe,expressions,horizon,train_end,test_end):
    if not 1<=horizon<=60 or not train_end<test_end or not 1<=len(expressions)<=100 or not universe:
        raise ValueError("实验参数无效")
    if any(s.basis!="hfq" or s.as_of<test_end for s in universe): raise ValueError("因子实验需后复权及完整时间覆盖")
    results=[]
    for expr in dict.fromkeys(expressions):
        train=[];test=[]
        for s in universe:
            x=compute(s,expr)
            for i,v in enumerate(x[:-horizon]):
                if v is None: continue
                day=s.bars[i].day;end=s.bars[i+horizon].day
                pair=(v,s.bars[i+horizon].close/s.bars[i].close-1)
                if end<=train_end:train.append(pair)
                elif train_end<day and end<=test_end:test.append(pair)
        def ic(pairs):
            return _corr([p[0] for p in pairs],[p[1] for p in pairs]) if len(pairs)>=20 else None
        results.append({"expression":expr,"train_ic":ic(train),"test_ic":ic(test),"train_samples":len(train),"test_samples":len(test)})
    usable=[r for r in results if r["train_ic"] is not None]
    best=max(usable,key=lambda r:abs(r["train_ic"])) if usable else None
    return {"selection":best,"results":results,"selection_rule":"largest absolute training IC, never test IC",
            "warning":"混合样本IC为研究统计；不代表截面RankIC、收益或真实可成交性"}
