"""Explicit budgeted PPO research. Uses the same raw-price daily simulator.
No live orders, future observations, scheduled work, or autonomous agents.
"""
from datetime import date
from math import log
from .backtest import run
from .learning import features
from .domain import Series
from .evidence import canonical,series_payload
import hashlib

def experiment(raw,signal,train_end,test_end,steps=512,capital=100000,engine="sb3"):
    import gymnasium as gym
    import numpy as np
    from stable_baselines3 import PPO
    if not isinstance(steps,int) or not 128<=steps<=10000:raise ValueError("训练预算范围128—10000步")
    if not train_end<test_end<=raw.as_of or raw.ticker!=signal.ticker or raw.basis!="raw" or signal.basis!="hfq":
        raise ValueError("需要同证券原始价、后复权价及独立训练测试截止日")
    dates=[b.day for b in raw.bars]
    if dates!=[b.day for b in signal.bars] or raw.as_of!=signal.as_of:raise ValueError("行情日历不一致")
    if any(b.suspended is None or (not b.unlimited and (b.limit_up is None or b.limit_down is None)) for b in raw.bars):
        raise ValueError("强化学习必须具备逐交易日交易状态与涨跌停证据")
    f={i:v for i,_,v in features(signal)}
    train=[i for i in f if i+1<len(dates) and dates[i+1]<=train_end]
    test=[i for i in f if train_end<dates[i] and i+1<len(dates) and dates[i+1]<=test_end]
    if min(len(train),len(test))<20 or any(y!=x+1 for seq in (train,test) for x,y in zip(seq,seq[1:])):
        raise ValueError("训练和测试各需至少20个连续有效因子观测")
    class Env(gym.Env):
        def __init__(self,indices):
            super().__init__()
            self.indices=indices;self.action_space=gym.spaces.Discrete(2)
            self.observation_space=gym.spaces.Box(low=-1e6,high=1e6,shape=(len(f[indices[0]])+1,),dtype=np.float32)
        def obs(self,i,invested):
            return np.clip(np.array([*f[i],invested],dtype=np.float32),-1e6,1e6)
        def reset(self,seed=None,options=None):
            super().reset(seed=seed)
            self.pos=0;self.targets={};self.last=capital;self.result=None
            return self.obs(self.indices[0],0),{}
        def step(self,action):
            i=self.indices[self.pos];self.targets[dates[i]]=int(action)
            # The only newly visible bar is the next completed session, after the decision.
            d=dates[i+1]
            result=run(raw.prefix(d),signal.prefix(d),self.targets,capital=capital)
            equity=result["equity"][-1]["equity"];reward=log(equity/self.last)
            self.last=equity;self.result=result;self.pos+=1
            done=self.pos==len(self.indices)
            nxt=self.obs(self.indices[-1] if done else self.indices[self.pos],int(result["shares"]>0))
            return nxt,reward,done,False,{"equity":equity}
    env=Env(train)
    kwargs={"n_steps":64,"batch_size":32,"n_epochs":3,"learning_rate":.0003,"device":"cpu"}
    if engine=="finrl":
        from finrl.agents.stablebaselines3.models import DRLAgent
        agent=DRLAgent(env)
        model=agent.get_model("ppo",model_kwargs=kwargs,seed=42,verbose=0)
        model=agent.train_model(model,"alphastock",total_timesteps=steps)
    elif engine=="sb3":
        model=PPO("MlpPolicy",env,seed=42,verbose=0,**kwargs);model.learn(total_timesteps=steps)
    else:raise ValueError("未知强化学习引擎")
    env_test=Env(test);obs,_=env_test.reset();actions=[]
    for i in test:
        action,_=model.predict(obs,deterministic=True)
        actions.append({"decision_date":dates[i].isoformat(),"target":int(action)})
        obs,_,done,_,_=env_test.step(int(action))
        if done:break
    end=dates[test[-1]+1];buy_hold=run(raw.prefix(end),signal.prefix(end),{dates[test[0]]:1},capital=capital)
    result=env_test.result
    return {"engine":engine,"algorithm":"PPO","seed":42,"train_end":train_end.isoformat(),"test_end":end.isoformat(),
            "train_decisions":len(train),"test_decisions":len(test),"requested_steps":steps,"actual_steps":int(model.num_timesteps),
            "test":result,"baseline":{"cash_return":0,"buy_hold_return":buy_hold["net_return"],"buy_hold_drawdown":buy_hold["max_drawdown"]},
            "decisions":actions,"inputs":{"raw":hashlib.sha256(canonical(series_payload(raw)).encode()).hexdigest(),"signal":hashlib.sha256(canonical(series_payload(signal)).encode()).hexdigest()},
            "limitations":["单证券0/1仓位研究；尚非多资产连续权重模型","训练回放无实盘、无开盘流动性证据时使用无限流动性假设","公司行动缺少明确结算时拒绝实验"]}
