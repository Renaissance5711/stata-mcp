"""Run python tests/check_wenyi_dta.py /path/to/knowledge-work-plugins/wenyi-lab"""
import asyncio, json, sys, tempfile
from pathlib import Path
import pandas as pd
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

server = Path(__file__).resolve().parents[1] / "src" / "wenyi_dta.py"


async def check(root):
    def write(name, fields, rows):
        df = pd.DataFrame(rows, columns=fields.split())
        df.to_stata(root / (name + ".dta"), write_index=False, version=118)
    write("companies", "source company city sector excerpt",
          [["C02","远杉","上海","机器人","研发"],["C03","云堤","苏州","机器人","量产"]])
    write("policies", "source product field value",
          [["A2","A","除外责任","未授权改装"],["C2","C","除外责任","未披露"],["A3","A","免赔额","2000 元"]])
    write("reports", "source previous current",
          [["F01",100,125],["F02",200,180],["F03",0,15],["F04",20,None]])
    proc = StdioServerParameters(command=sys.executable, args=[str(server)],
                                 env={"WENYI_DTA_DIR":str(root)})
    async with stdio_client(proc) as (r,w), ClientSession(r,w) as session:
        await session.initialize()
        tools = {t.name for t in (await session.list_tools()).tools}
        async def call(name, args, error=False):
            assert name in tools
            reply = await session.call_tool(name, args)
            assert bool(reply.isError) == error, reply
            if not error:
                return json.loads(reply.content[0].text)
        data = []
        for skill in ["industry-research","insurance-compare","financial-research"]:
            md = (Path(sys.argv[1])/skill/"SKILL.md").read_text(encoding="utf8")
            ex = json.loads(md.split("```json")[1].split("```")[0])
            data.append(await call(ex["tool"],ex["arguments"]))
        assert [x["source"] for x in data[0]["rows"]] == ["C02"]
        assert [x["value"] for x in data[1]["rows"]] == ["未授权改装","未披露"]
        assert data[2]["change_pct"] == 25
        assert (await call("dta_companies",dict(sector="机器人")))["total"] == 2
        assert (await call("dta_companies",dict(sector="其他")))["total"] == 0
        assert (await call("dta_compare",dict(products=["A"])))["total"] == 2
        await call("dta_compare",dict(products=[]),True)
        for key, delta, pct in [("F02",-20,-10),("F03",15,None)]:
            out = await call("dta_revenue",dict(report=key))
            assert out["delta"] == delta and out["change_pct"] == pct
        for key in ["F04","missing"]:
            await call("dta_revenue",dict(report=key),True)
        print(json.dumps(data,ensure_ascii=False))
        print("PASS: 3 Skill examples + 8 additional MCP calls")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(check(Path(tmp)))
