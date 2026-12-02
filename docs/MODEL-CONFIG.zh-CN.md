# 模型分层与统一配置（2026-12-02）

用户确认：DeepSeek、LightGBM、Ridge、Kronos 为重点模型能力；FinGPT、PPO为可选专项。保留现有Python内核，不恢复已撤回的Android专项。

| 模型 | 职责 | 配置 |
|---|---|---|
| DeepSeek | 推荐云端综合研判、金融文本 | DEEPSEEK_API_KEY；fast=deepseek-flash，deep=deepseek-v4-pro |
| Ridge | 轻量统计预测与基准 | quant依赖、本地训练 |
| LightGBM | 非线性因子选股、收益预测 | quant依赖、本地训练 |
| Kronos-small | 专业OHLCV多路径预测 | 固定源码、固定权重；prepare-kronos、kronos依赖 |
| FinGPT | 本地金融文本专项 | nlp依赖及合法本地权重，可选 |
| PPO | 策略学习 | rl依赖，可选 |

基础指标、波浪、股性、共振、统计预测、确定性筛选及回测无需任何AI模型。Qlib、AlphaSift等仍按需安装，原有功能保留。DeepSeek不能替代实际行情与确定性计算。Ridge/LightGBM保留冻结样本、独立留出及成本检验。

## 用户使用
- 基础：pip install -e .；量化：pip install -e '.[data,quant]'；alphastock model-status 查看依赖及凭据状态，不输出密钥。
- 设置DEEPSEEK_API_KEY后，alphastock web --workspace .alphastock，在综合研判勾选云端分析或使用DeepSeek金融文本入口。CLI research加--interpret --deepseek-mode fast（深度deep）；deepseek-text --texts texts.json --deepseek-mode fast。未主动启用时不调用云端。
- Agent启动alphastock mcp --workspace .alphastock，默认仅本地工具；显式指定--allow-cloud-mcp后提供deepseek-research/deepseek-text，所有云端调用均可能产生费用并发送输入证据。外部Agent也可直接使用本地计算工具。
- Kronos：独立环境pip install -e '.[kronos]'，alphastock prepare-kronos --kronos-checkout /自己的目录/kronos。亦可设置ALPHASTOCK_KRONOS_DIR。首次显式预测按固定版本下载权重。上游huggingface-hub固定0.33.1，与FinGPT nlp依赖范围冲突，分开环境，不自动覆盖依赖。FinGPT可用ALPHASTOCK_FINGPT_DIR配置。
- 旧自定义兼容接口保留，需明确指定--llm-endpoint与--llm-model；使用独立ALPHASTOCK_LLM_KEY。官方DeepSeek专用入口只使用DEEPSEEK_API_KEY。

DeepSeek固定官方HTTPS接口，禁止重定向、限制输入与输出预算、验证JSON/证据ID/分类标签，归档实际模型、请求ID、摘要及token用量；不归档Key或思考内容。模型状态检查不验证真实联网，离线测试使用明确标注的夹具。实际API及中文A股质量仍需独立验证。

官方参考：https://api-docs.deepseek.com/zh-cn/api/create-chat-completion/ 、https://api-docs.deepseek.com/zh-cn/guides/json_mode/ 、https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/ 。

P5真实成本、全市场/退市覆盖与准入门槛保持不变；P6—P10遵循顺序门禁。FinGPT原生运行成功记录保留，FinGPT/PPO继续作为可选专项。桌面和 Agent 分别验收安装部署、基础无模型运行及可选模型配置。

真实DeepSeek验证：配置仓库Actions Secret DEEPSEEK_API_KEY后，手动运行“DeepSeek云端实源接口验收”；两次真实API请求检查分类与证据输出，样本文本明确为合成合同测试，不代表真实市场准确率。无需把API Key写入PR、命令或源码。Kronos专项使用同一公开安装入口与固定权重执行。

真实成本数据可独立选择CNEquity或Tushare+BaoStock；后者无需自建数据湖，需有Tushare历史限价/分红权限的TUSHARE_TOKEN。两种路径均保持完整实证标准，详见 P5-VALIDATION.zh-CN.md。

## 多模型联合研判
在统计预测、Ridge/LightGBM模型推理或Kronos完成后，将研究记录编号填入综合研判的 prediction_run_ids（JSON正整数数组，最多12项）。系统只引用完成的归档结果，并逐一校验相同证券、截至日、复权口径及完整行情快照。DeepSeek接收每种预测的方法、期限、区间、路径分布摘要和证据编号，不直接平均不同期限或虚构一致概率；不自动下载或运行其他模型。MCP的deepseek-research亦接受该参数。原始档案及完整结果摘要保留，预测方法的正式准入仍由真实独立检验决定。

Kronos固定权重已有真实小样本评估：12组5日预测弱于历史统计和持平基准，模型输出及模型状态显示research_only_underperformed、实测指标、版本和来源。保留专业研究用途，综合研判不得提高其优先权。详细记录见 P5-VALIDATION.zh-CN.md。中文文本完整独立评分使用授权StockB测试集与probe_text_quality.py；本地FinGPT与显式授权DeepSeek均可评分。
