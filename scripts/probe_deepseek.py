"""Opt-in live API acceptance; real API, explicitly synthetic protocol inputs."""
from alphastock.deepseek import sentiment
from alphastock.research import synthesize_deepseek
import json

def main():
    texts=["公司公告年度归母净利润同比大幅增长。","公司公告年度归母净利润同比下降。","董事会将于下周二召开例行会议。"]
    out=sentiment(texts)
    assert [r["label"] for r in out["rows"]]==["positive","negative","neutral"],"基础金融语义合同未通过"
    research=synthesize_deepseek({"symbol":"fixture","evidence":{"source":{"note":"合成协议测试数据"},"technical":{"close":10,"ma5":9}}})
    assert research["model_interpretation"]["claims"],"综合分析缺少证据判断"
    print(json.dumps({"classification":out["cloud_receipt"],"research":research["cloud_receipt"],"labels":[r["label"] for r in out["rows"]],"scope":"真实API协议及合成文本烟雾测试；不代表中文A股实际预测准确率"},ensure_ascii=False))

if __name__=="__main__":main()
