import { DatabaseSync } from "node:sqlite";
import { existsSync } from "node:fs";
import { join } from "node:path";

type Item = { attempts?:number; id:string; text:string; status:string; acceptance?:string; dependencies?:string[]; executor?:string; dispatchId?:string; report?:string; unsuccessful?:boolean; evidence?:string };
type Command = { action:string; id?:string; text?:string; status?:string; sessionId?:string; acceptance?:string; dependencies?:string[]; executor?:string; dispatchId?:string; report?:string; unsuccessful?:boolean; evidence?:string };

function validateDependencies(list:Item[], id:string, dependencies:string[]) {
  const visited = new Set<string>();
  function visit(key:string) {
    if (key === id) throw Error("Cyclic plan dependencies");
    if (visited.has(key)) return;
    visited.add(key);
    const item = list.find(item => item.id === key);
    if (!item) throw Error("Unknown predecessor");
    item.dependencies?.forEach(visit);
  }
  dependencies.forEach(visit);
}

export function sessionPlan(directory:string, sessionId:string, role:string) {
  const path = join(directory, "todos.sqlite");
  function open() {
    const db = new DatabaseSync(path);
    db.exec("PRAGMA busy_timeout=5000; CREATE TABLE IF NOT EXISTS plan (session TEXT PRIMARY KEY, items TEXT NOT NULL); CREATE TABLE IF NOT EXISTS summary (session TEXT, items TEXT NOT NULL); CREATE TABLE IF NOT EXISTS receipt (session TEXT, call TEXT, result TEXT NOT NULL, PRIMARY KEY(session,call))");
    return db;
  }
  function items(db:DatabaseSync):Item[] {
    const row = db.prepare("SELECT items FROM plan WHERE session=?").get(sessionId);
    if (row) return JSON.parse(String(row.items));
    const legacy = join(directory, "..", "..", "horizon.sqlite3");
    if (!existsSync(legacy)) return [];
    const host = new DatabaseSync(legacy, {readOnly:true});
    try {
      host.exec("PRAGMA busy_timeout=5000");
      const task = host.prepare("SELECT json_extract(result, '$.todos') AS todos FROM agent_tasks WHERE json_extract(result, '$.session_id')=?").get(sessionId);
      const old: Array<Item & {review_id?:string}> = JSON.parse(String(task?.todos ?? "[]"));
      return old.map((item,index) => ({...item,status:item.status === "active" ? "pending" : item.status,id:item.id ?? item.review_id ?? `legacy-${index+1}`}));
    } finally { host.close(); }
  }
  return {
    summaries():Item[][] {
      const db = open();
      try { return db.prepare("SELECT items FROM summary WHERE session=? ORDER BY rowid").all(sessionId).map(row => JSON.parse(String(row.items))); } finally { db.close(); }
    },
    read() {
      const db = open();
      try { return items(db); } finally { db.close(); }
    },
    async apply(call:string, command:Command) {
      if (role !== "char-main" || (command.sessionId !== undefined && command.sessionId !== sessionId)) throw Error("Session plan access denied");
      const db = open();
      try {
        db.exec("BEGIN IMMEDIATE");
        const previous = db.prepare("SELECT result FROM receipt WHERE session=? AND call=?").get(sessionId,call);
        if (previous) return JSON.parse(String(previous.result)) as Item[];
        let list = items(db);
        const index = list.findIndex(item => item.id === command.id);
        switch (command.action) {
          case "create":
            if (!command.id?.trim() || !command.text?.trim() || index >= 0) throw Error("Unique id and text required");
            if (!command.acceptance?.trim()) throw Error("Acceptance criteria required");
            validateDependencies(list,command.id,command.dependencies ?? []);
            list.push({id:command.id, text:command.text, acceptance:command.acceptance, dependencies:command.dependencies ?? [], status:"pending"});
            break;
          case "update":
            if (index < 0) throw Error("Unknown item");
            if (command.dependencies) {
              if (list[index].status !== "pending") throw Error("Only pending dependencies are editable");
              validateDependencies(list,list[index].id,command.dependencies);
              list[index].dependencies = command.dependencies;
            }
            if (command.status) {
              if (!["pending","done","failed"].includes(command.status)) throw Error("Invalid status");
              if (command.status === "done" && (list[index].status !== "active" || !list[index].report || list[index].unsuccessful || !command.evidence?.trim())) throw Error("Review the executor report and provide acceptance evidence");
              const item = list[index];
              if (command.status !== "done") {
                if (!command.evidence?.trim()) throw Error("Record the unmet criterion and supporting evidence");
                if (item.status === "pending" && command.status === "failed") {
                  if (!item.dependencies?.some(id => list.find(other => other.id === id)?.status === "failed")) throw Error("Unexecuted failure requires a failed predecessor");
                } else if (item.status !== "active" || !item.report) throw Error("Review the active executor report");
                else if (command.status === "failed" && (item.attempts ?? 1) < 4) throw Error("Retries remain");
              }
              item.status = command.status === "pending" && (item.attempts ?? 1) >= 4 ? "failed" : command.status;
              list[index].evidence = command.evidence;
            }
            break;
          case "dispatch":
            if (index < 0 || list[index].status !== "pending" || !command.executor) throw Error("Pending plan item and executor required");
            if (list[index].dependencies?.some(id => list.find(item => item.id === id)?.status !== "done")) throw Error("Blocked by unfinished predecessor");
            Object.assign(list[index],{status:"active",attempts:(list[index].attempts ?? 0)+1,executor:command.executor,dispatchId:call,report:undefined,unsuccessful:undefined});
            break;
          case "report":
            if (index < 0 || list[index].status !== "active" || list[index].dispatchId !== command.dispatchId || !command.report) throw Error("Report requires the active dispatch");
            list[index].report = command.report;
            list[index].unsuccessful = command.unsuccessful;
            break;
          case "delete":
            if (index < 0 || list.some(item => item.dependencies?.includes(command.id!))) throw Error("Unknown item or dependent exists");
            list.splice(index,1);
            break;
          case "clear":
            if (list.some(item => !["done","failed"].includes(item.status))) throw Error("Finish outstanding items before clearing");
            if (list.length) db.prepare("INSERT INTO summary VALUES (?,?)").run(sessionId,JSON.stringify(list));
            list = [];
            break;
          default: throw Error("Unknown plan action");
        }
        const json = JSON.stringify(list);
        db.prepare("INSERT OR REPLACE INTO plan VALUES (?,?)").run(sessionId,json);
        db.prepare("INSERT INTO receipt VALUES (?,?,?)").run(sessionId,call,json);
        db.exec("COMMIT");
        return list;
      } finally { db.close(); }
    }
  };
}
