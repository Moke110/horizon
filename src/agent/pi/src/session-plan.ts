import { DatabaseSync } from "node:sqlite";
import { existsSync } from "node:fs";
import { join } from "node:path";

type Item = { id:string; text:string; status:string };
type Command = { action:string; id?:string; text?:string; status?:string; sessionId?:string };

export function sessionPlan(directory:string, sessionId:string, role:string) {
  const path = join(directory, "todos.sqlite");
  function open() {
    const db = new DatabaseSync(path);
    db.exec("PRAGMA busy_timeout=5000; CREATE TABLE IF NOT EXISTS plan (session TEXT PRIMARY KEY, items TEXT NOT NULL); CREATE TABLE IF NOT EXISTS receipt (session TEXT, call TEXT, result TEXT NOT NULL, PRIMARY KEY(session,call))");
    return db;
  }
  function items(db:DatabaseSync):Item[] {
    const row = db.prepare("SELECT items FROM plan WHERE session=?").get(sessionId);
    if (row) return JSON.parse(String(row.items));
    const legacy = join(directory, "..", "..", "horizon.sqlite3");
    if (!existsSync(legacy)) return [];
    const host = new DatabaseSync(legacy, {readOnly:true});
    try {
      const task = host.prepare("SELECT json_extract(result, '$.todos') AS todos FROM agent_tasks WHERE json_extract(result, '$.session_id')=?").get(sessionId);
      const old: Array<Item & {review_id?:string}> = JSON.parse(String(task?.todos ?? "[]"));
      return old.map((item,index) => ({...item,id:item.id ?? item.review_id ?? `legacy-${index+1}`}));
    } finally { host.close(); }
  }
  return {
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
            list.push({id:command.id, text:command.text, status:"pending"});
            break;
          case "update":
            if (index < 0 || !command.status || !["pending","active","done","failed"].includes(command.status)) throw Error("Invalid plan update");
            list[index].status = command.status;
            break;
          case "delete":
            if (index < 0) throw Error("Unknown plan item");
            list.splice(index,1);
            break;
          case "clear": list = []; break;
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
