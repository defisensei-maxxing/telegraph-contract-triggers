// Runs a list of Telegraph MCP tool calls through the official server over stdio and saves every request and reply.
// node run.mjs calls.json out.json
import { spawn } from "node:child_process"; import fs from "node:fs"; import { createInterface } from "node:readline"
const [,, inp, out] = process.argv; const calls = JSON.parse(fs.readFileSync(inp, "utf8"))
const p = spawn("npx", ["-y", "@telegraphprotocol/telegraph-protocol-mcp@latest"], { stdio: ["pipe", "pipe", "inherit"] })
const wait = new Map(); let id = 0
createInterface({ input: p.stdout }).on("line", l => { let m; try { m = JSON.parse(l) } catch { return } if (wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id) } })
const rpc = (method, params) => new Promise((ok, no) => { const i = ++id; const t = setTimeout(() => no(new Error("timeout")), 180000); wait.set(i, m => { clearTimeout(t); ok(m) }); p.stdin.write(JSON.stringify({ jsonrpc: "2.0", id: i, method, params }) + "\n") })
const init = await rpc("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "sensei-mcp-evidence", version: "1.0" } })
p.stdin.write(JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) + "\n")
const rec = { client: "Official Telegraph MCP server over stdio", server: init.result.serverInfo, started: new Date().toISOString(), calls: [] }
for (const c of calls) {
  const at = new Date().toISOString(), t0 = Date.now(); let r; try { r = await rpc("tools/call", { name: c.tool, arguments: c.args || {} }) } catch (e) { r = { error: { message: e.message } } }
  rec.calls.push({ why: c.why, tool: c.tool, args: c.args || {}, at, ms: Date.now() - t0, reply: r.result ?? r.error }); fs.writeFileSync(out, JSON.stringify(rec, null, 1))
  console.log(`\n### ${c.tool} ${JSON.stringify(c.args || {}).slice(0, 160)}\n` + (r.result?.content?.map(x => x.text).join("\n") ?? JSON.stringify(r.error)).slice(0, +process.env.CUT || 1500))
}
p.kill(); process.exit(0)
