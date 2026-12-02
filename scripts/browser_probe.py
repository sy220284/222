"""Actual browser: start empty, import data, analyze, persist and reload."""
import tempfile,threading
from alphastock.asgi import bind,server_for
from time import monotonic,sleep
from datetime import date,timedelta
from pathlib import Path
from alphastock.workspace import Workspace
from playwright.sync_api import sync_playwright

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    fixture=root/"data.csv"
    lines=["symbol,trade_date,open,high,low,close,volume"]
    for i in range(150):
        d=date(2024,1,1)+timedelta(days=i);p=10+i/100
        lines.append(f"600519.SH,{d},{p},{p},{p},{p},1000")
    fixture.write_text("\n".join(lines),encoding="utf-8")
    from contextlib import closing
    from alphastock import evidence
    workspace=Workspace(root/"work")
    with closing(evidence.connect(workspace.path)) as db:
        digest=evidence.store(db,"financial-reconstruction",{"symbol":"600519.SH","rows":[{"symbol":"600519.SH","report_period":"2023-12-31","published_date":"2024-03-01","fixture_value":i} for i in range(3)]})
    with bind() as sock:
        port=sock.getsockname()[1]
        server=server_for(workspace,sock)
        thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]});thread.start()
        try:
            deadline=monotonic()+10
            while not server.started and monotonic()<deadline:sleep(.02)
            assert server.started
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True)
                page=browser.new_page(viewport={"width":1280,"height":900})
                errors=[]
                page.on("pageerror",lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{port}")
                page.get_by_text("工作区已加载",exact=True).wait_for()
                page.get_by_role("button",name="冻结证据分页",exact=True).click()
                page.locator('input[name="digest"]').fill(digest)
                page.locator('input[name="limit"]').fill("2")
                page.get_by_role("button",name="执行研究").click()
                page.get_by_text("1–2 / 3",exact=True).wait_for()
                page.get_by_role("button",name="下一批证据",exact=True).click()
                page.get_by_text("3–3 / 3",exact=True).wait_for()
                page.get_by_role("button",name="上一批证据",exact=True).click()
                page.get_by_text("1–2 / 3",exact=True).wait_for()
                page.get_by_role("button",name="财务质量与风险",exact=True).click()
                assert page.locator('input[name="period"]').count()==1
                page.get_by_role("button",name="模型配置与可用性",exact=True).click()
                page.get_by_role("button",name="执行研究").click()
                page.get_by_text("操作完成",exact=True).wait_for()
                assert page.locator("#content").get_by_text("DeepSeek",exact=True).count()>0
                assert page.locator("#content").get_by_text("Ridge",exact=True).count()>0
                page.get_by_role("button",name="导入 CSV",exact=True).click()
                page.locator("#asof").fill(d.isoformat())
                page.locator('input[type=file]').set_input_files(str(fixture))
                page.get_by_role("button",name="执行研究").click()
                page.get_by_text("操作完成",exact=True).wait_for()
                page.locator("#ticker").fill("600519.SH")
                page.get_by_role("button",name="技术与波浪",exact=True).click()
                page.get_by_role("button",name="执行研究").click()
                page.get_by_text("操作完成",exact=True).wait_for()
                page.get_by_label("可缩放交互K线图").locator("canvas").first.wait_for(state="visible")
                assert page.locator("script[src*=workbench]").count()==1
                page.get_by_role("button",name="周线",exact=True).click()
                page.get_by_text("最后一个聚合周期的指标为暂态，尚未参与波浪确认。",exact=True).wait_for()
                page.get_by_role("button",name="月线",exact=True).click()
                page.get_by_label("可缩放交互K线图").locator("canvas").first.wait_for(state="visible")
                page.get_by_role("button",name="MA20",exact=True).click()
                assert page.get_by_role("button",name="MA20",exact=True).get_attribute("aria-pressed")=="false"
                page.get_by_role("button",name="日线",exact=True).click()
                page.get_by_text("多周期趋势",exact=True).wait_for()
                page.get_by_text("股性与历史风险",exact=True).wait_for()
                page.get_by_text("市场及行业共振",exact=True).wait_for()
                page.get_by_role("button",name="记录预测",exact=True).click()
                page.get_by_role("button",name="执行研究").click()
                page.get_by_text("操作完成",exact=True).wait_for()
                page.reload()
                page.get_by_text("工作区已加载",exact=True).wait_for()
                page.get_by_role("button",name="预测台账",exact=True).click()
                page.get_by_role("button",name="执行研究").click()
                page.get_by_text("操作完成",exact=True).wait_for()
                assert page.locator("#content").get_by_text("600519.SH",exact=True).count()>0
                page.get_by_role("button",name="波浪目标历史核验",exact=True).click()
                page.locator('input[name="start"]').fill("2024-01-01")
                page.get_by_role("button",name="执行研究").click()
                page.get_by_text("操作完成",exact=True).wait_for()
                assert page.locator("#content").get_by_text("研究编号：",exact=False).count()>0
                page.get_by_role("button",name="研究历史",exact=True).click()
                page.get_by_role("button",name="执行研究").click()
                page.get_by_text("操作完成",exact=True).wait_for()
                assert page.locator("#content").get_by_text("wave-validation",exact=True).count()>0
                page.get_by_role("button",name="研究记录详情",exact=True).click()
                page.locator('input[name="id"]').fill("1")
                page.get_by_role("button",name="执行研究").click()
                page.get_by_text("操作完成",exact=True).wait_for()
                assert not errors,errors
                page.get_by_role("button",name="历史行情区间",exact=True).click()
                page.locator('input[name="start"]').fill("2024-01-01")
                page.get_by_role("button",name="执行研究").click()
                page.get_by_text("操作完成",exact=True).wait_for()
                page.get_by_label("可缩放交互K线图").locator("canvas").first.wait_for(state="visible")
                page.get_by_role("button",name="启动后台研究",exact=True).click()
                page.locator('select[name="action"]').select_option("analyze")
                page.locator('textarea[name="arguments"]').fill('{"ticker":"600519.SH","basis":"hfq","as_of":"'+d.isoformat()+'"}')
                page.get_by_role("button",name="执行研究").click()
                page.get_by_text("操作完成",exact=True).wait_for()
                page.locator(".task-panel h3").filter(has_text="已完成").wait_for(timeout=20000)
                assert page.locator(".timeline li").count()>=2
                page.get_by_role("button",name="查看归档结果",exact=True).click()
                page.get_by_label("可缩放交互K线图").locator("canvas").first.wait_for(state="visible")
                page.get_by_role("button",name="重新连接事件",exact=True).click()
                page.get_by_text("连接已结束，可从上次事件序号继续读取",exact=True).wait_for()
                assert not errors,errors
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                browser.close()
        finally:server.should_exit=True;thread.join(10)
