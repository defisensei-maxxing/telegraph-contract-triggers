"""One real contract or shopping question per Miner, asked by a LangChain agent through the official Telegraph MCP server.
LangChain is a listed platform at https://anjoman.ai/dashboard/integrations. Setup follows Telegraph's own examples/langchain.

  pip install -r requirements.txt
  python agent.py --list                 free: connects and lists the tools
  python agent.py questions.json out.json   paid: about 0.01 test USDC a question, from testnet escrow
"""
import asyncio, datetime as dt, json, os, re, sys
from importlib.metadata import version
from langchain_mcp_adapters.client import MultiServerMCPClient

SERVER = "@telegraphprotocol/telegraph-protocol-mcp@2.4.5"
RULES = """You answer questions with Telegraph Miners. For each question call telegraph_ask_miner exactly once, with the miner,
endpoint and method you are given and a payload of {"question": <the user's words, unchanged>}, or {"contract": ...} where told.
Never call another paid tool and never retry. Then reply in one or two sentences using only what the Miner said, and name the Miner."""
KEEP = ("PATH", "HOME", "HTTPS_PROXY", "NODE_EXTRA_CA_CERTS", "TELEGRAPH_PRIVATE_KEY", "TELEGRAPH_NETWORK", "TELEGRAPH_URL")

PAID = set()  # one paid call for each question, whatever the model decides

async def once(request, handler):
    """Gemini writes free-form objects as text, so the payload is turned back into an object. A second paid call is refused."""
    args = dict(request.args)
    if isinstance(args.get("payload"), str): args["payload"] = json.loads(args["payload"])
    if request.name == "telegraph_ask_miner":
        key = args.get("miner")
        if key in PAID: raise RuntimeError("Already asked once.")
        PAID.add(key)
    return await handler(request.override(args=args))

async def main():
    client = MultiServerMCPClient({"telegraph": {"transport": "stdio", "command": "npx", "args": ["-y", SERVER], "env": {k: os.environ[k] for k in KEEP if k in os.environ}}}, tool_interceptors=[once])
    tools = await client.get_tools(); print(len(tools), "tools:", ", ".join(t.name for t in tools))
    if sys.argv[1] == "--list": print(next(t for t in tools if t.name == "telegraph_ask_miner").args_schema); return
    from langchain.agents import create_agent
    from langchain_google_genai import ChatGoogleGenerativeAI
    model = os.environ.get("MODEL", "gemini-3.5-flash-lite")
    agent = create_agent(ChatGoogleGenerativeAI(model=model, vertexai=True, project=os.environ["CLOUDSDK_CORE_PROJECT"], location="global"), [t for t in tools if t.name == "telegraph_ask_miner"], system_prompt=RULES)
    rec = {"client": f"LangChain {version('langchain')}, langchain-mcp-adapters {version('langchain-mcp-adapters')}", "server": SERVER, "model": model, "network": "Telegraph testnet, paid from escrow", "answers": []}
    for q in json.load(open(sys.argv[1])):
        at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        ask = f"Miner: {q['miner']}. Endpoint: {q['endpoint']}. Method: POST. Payload field: {q.get('field', 'question')}.\nQuestion: {q['question']}"
        try: out = (await agent.ainvoke({"messages": [("user", ask)]}, {"recursion_limit": 6}))["messages"]
        except Exception as e: rec["answers"].append({**q, "at": at, "error": str(e)[:500]}); print("ERROR", q["miner"], str(e)[:200]); continue
        rec["answers"].append({**q, "at": at, "tool_calls": [c for m in out for c in getattr(m, "tool_calls", [])], "miner_reply": [m.content for m in out if m.type == "tool"], "agent_answer": out[-1].text})
        json.dump(rec, open(sys.argv[2], "w"), indent=1, default=str); print("\n#", q["miner"], *dict.fromkeys(re.findall(r"0x[0-9a-f]{64}", str(rec["answers"][-1]["miner_reply"]))), "\nagent:", out[-1].text)
asyncio.run(main())
