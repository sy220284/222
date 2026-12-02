"""Published, version-specific historical specialist model evidence.

Keep capability and effectiveness separate. This retrospective record was
observed on 2026-12-02; never use it for an earlier simulated trading decision.
"""
from copy import deepcopy

KRONOS_ASSESSMENT={
    "assessment_id":"kronos-real-v1:46794334322",
    "observed_at":"2026-12-02T02:24:43Z",
    "source_url":"https://github.com/sy220284/222/actions/runs/46794334322",
    "source_commit":"176ce82a3738963258ef628c0febcfaf26ad1d05",
    "revisions":{"code":"67b630e67f6a18c9e9be918d9b4337c960db1e9a",
                 "model":"901c26c1332695a2a8f243eb2f37243a37bea320",
                 "tokenizer":"409aada617f834f98d2008332ca154d930c9f72f"},
    "scope":{"symbols":["000001.SZ","600519.SH","601318.SH"],
             "origins":["2026-02-02","2026-05-06","2026-08-03","2026-11-02"],
             "cases":12,"horizon":5,"paths":12,"seed":222},
    "summary":{"kronos":{"mae_return":0.03418185342415056,"direction_accuracy":0.3333333333333333,"interval_coverage":0.3333333333333333,"path_mae_return":0.02731957173606333},
               "historical":{"mae_return":0.02757116197226142,"direction_accuracy":0.5,"interval_coverage":0.9166666666666666},
               "persistence":{"mae_return":0.027577945061657422,"direction_accuracy":0.0}},
    "calendar_digest":"6b032b2329b01fab90a31f285e5d0786fb725fb45e16d7f946fa9dd7a4bb0536",
    "input_digests":{"600519.SH":"849dfb11cbfc7dbcec2ef26c67d1c578671387aa58c625d5211e5c6e5e962a86",
                     "601318.SH":"190ec965c66329fea7c7e3ad3bf2c2fe41957aefbdb47540efdc1c71ccbfdb9c",
                     "000001.SZ":"d74436725b51fc93e7657cc6a5bc14f72ee3ec2f30e115a3526b99a6ac6991d7"},
    "status":"research_only_underperformed",
    "production_allowed":False,
    "beats_both_point_baselines":False,
    "limitations":["固定小样本，仅适用于上述版本及试验条件；不能外推为所有股票或其他期限的效果",
                   "当前回顾性验证结果不能进入早于观察时间的模拟交易决策",
                   "未经校准的预测区间；不得把路径频率解释为真实概率"]
}

def kronos_quality(revisions):
    if revisions!=KRONOS_ASSESSMENT["revisions"]:
        return {"status":"unverified_revision","production_allowed":False,
                "limitations":["当前权重版本没有匹配的真实历史评估记录"]}
    return deepcopy(KRONOS_ASSESSMENT)
