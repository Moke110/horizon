import { DatabaseSync } from "node:sqlite";
import { existsSync } from "node:fs";
import { join } from "node:path";

type TaskFields = {id:string; text:string; executor:string; acceptance:string; dependencies?:string[]};
type AcceptanceDecision = {status:"completed"|"failed"; evidence:string};
type AcceptanceCheck = {dispatchId:string; executor:string; basis:string; childId?:string; error?:string};
type Item = {
  taskId?:string; goal?:true; changes?:string[]; executorRole?:string; attempts?:number;
  id:string; text:string; status:string; acceptance?:string; dependencies?:string[]; executor?:string;
  dispatchId?:string; report?:string; unsuccessful?:boolean; evidence?:string; workChildId?:string;
  contextPercent?:number; acceptanceCheck?:AcceptanceCheck;
};
type Command = {
  action:string; goal?:TaskFields; subtasks?:TaskFields[]; taskId?:string; id?:string; text?:string;
  status?:string; sessionId?:string; acceptance?:string; dependencies?:string[]; executor?:string;
  dispatchId?:string; report?:string; unsuccessful?:boolean; evidence?:string; executorName?:string;
  childId?:string; contextPercent?:number; decision?:AcceptanceDecision;
};

function terminal(item:Item) {
  return ["completed","failed","removed"].includes(item.status);
}

function decisionIsValid(decision:AcceptanceDecision|undefined): decision is AcceptanceDecision {
  return !!decision && ["completed","failed"].includes(decision.status) &&
    typeof decision.evidence==="string" && decision.evidence.trim().length>0;
}

function applyDecision(item:Item, decision:AcceptanceDecision) {
  item.status=decision.status;
  item.evidence=decision.evidence;
}

function reviewBasis(item:Item, subtasks:Item[]) {
  return JSON.stringify(item.goal ? [item.text,item.acceptance,subtasks.map(child=>[
    child.id,child.status,child.workChildId,child.evidence,child.acceptanceCheck?.childId,
  ])] : [item.id,item.dispatchId,item.workChildId,item.report]);
}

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

function appendItem(list:Item[], fields:TaskFields, relationship:{taskId?:string; goal?:true}) {
  if (!fields?.id?.trim() || !fields.text?.trim() || !fields.executor?.trim() || !fields.acceptance?.trim())
    throw Error("Item id, description, executor and acceptance are required");
  if (list.some(item => item.id === fields.id)) throw Error("Unique item id required");
  validateDependencies(list,fields.id,fields.dependencies ?? []);
  list.push({...fields, ...relationship, status:"pending"});
}

function openTask(list:Item[], id:string | undefined) {
  const goal = list.find(item => item.goal && item.id === id);
  if (!goal || !["pending","in-progress"].includes(goal.status)) throw Error("Task is missing or locked");
  return goal;
}

function done(item:Item | undefined) {
  return item?.status === "done" || item?.status === "completed";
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
        const item = list[index];
        switch (command.action) {
          case "create_task":
            if (!command.goal || !command.subtasks?.length) throw Error("A goal and at least one sub-task are required");
            appendItem(list,command.goal,{goal:true});
            for (const fields of command.subtasks) appendItem(list,fields,{taskId:command.goal.id});
            break;
          case "append_subtask":
            openTask(list,command.taskId);
            if (!command.subtasks?.length) throw Error("At least one sub-task is required");
            for (const fields of command.subtasks) appendItem(list,fields,{taskId:command.taskId});
            break;
          case "dispatch_acceptance": {
            if (command.executor !== "char-executor" || !command.executorName?.trim())
              throw Error("Acceptance requires a named independent Executor");
            if (!item || (!item.goal && !item.taskId)) throw Error("Unknown task acceptance target");
            const goal = openTask(list,item.goal ? item.id : item.taskId);
            const subtasks = list.filter(child=>child.taskId===goal.id);
            if (item.goal ? subtasks.some(child=>!terminal(child)) :
                item.status!=="in-progress" || !item.report || item.unsuccessful)
              throw Error(item.goal ? "All sub-tasks must be terminal before accepting the goal" : "Acceptance requires a submitted sub-task result");
            if (item.acceptanceCheck && !item.acceptanceCheck.error) throw Error("Acceptance already in progress");
            item.acceptanceCheck={dispatchId:call,executor:command.executorName,basis:reviewBasis(item,subtasks)};
            goal.status="in-progress";
            break;
          }
          case "report_acceptance": {
            const check=item?.acceptanceCheck;
            if (!check || check.dispatchId!==command.dispatchId || check.childId || check.error)
              throw Error("An active acceptance assignment is required");
            const goal=openTask(list,item.goal ? item.id : item.taskId);
            const subtasks=list.filter(child=>child.taskId===goal.id);
            if (reviewBasis(item,subtasks)!==check.basis) {
              check.error="Task changed during acceptance; assign a fresh Executor";
              break;
            }
            if (command.unsuccessful || !command.childId || !decisionIsValid(command.decision)) {
              check.error=command.evidence || "Independent Executor returned no valid acceptance decision";
              break;
            }
            if (item.goal ? subtasks.some(child=>[
              child.workChildId,child.acceptanceCheck?.childId,
            ].includes(command.childId)) : item.workChildId===command.childId)
              throw Error("Acceptance Executor must be independent");
            check.childId=command.childId;
            applyDecision(item,command.decision);
            break;
          }
          case "finish_task":
            throw Error("Delegate independent Executor acceptance of the goal");
          case "edit_item":
          case "remove_subtask":
            if (!item || (!item.goal && !item.taskId) || item.status !== "pending" || item.attempts)
              throw Error("Item is locked or missing");
            if (item.taskId) openTask(list,item.taskId);
            if (!command.evidence?.trim()) throw Error("Give a reason for the change");
            if (command.action === "remove_subtask") {
              if (!item.taskId) throw Error("Only sub-tasks can be removed");
              item.status = "removed";
            } else {
              for (const field of ["text","executor","acceptance"] as const) {
                if (command[field] === undefined) continue;
                if (!command[field]?.trim()) throw Error("Item fields cannot be blank");
                item[field] = command[field];
              }
              if (command.dependencies) {
                validateDependencies(list,item.id,command.dependencies);
                item.dependencies = command.dependencies;
              }
            }
            (item.changes ??= []).push(command.evidence);
            break;
          case "create":
            if (!command.id?.trim() || !command.text?.trim() || index >= 0) throw Error("Unique id and text required");
            if (!command.acceptance?.trim()) throw Error("Acceptance criteria required");
            validateDependencies(list,command.id,command.dependencies ?? []);
            list.push({id:command.id, text:command.text, acceptance:command.acceptance, dependencies:command.dependencies ?? [], status:"pending"});
            break;
          case "update":
            if (index < 0 || item.goal) throw Error("Unknown legacy item or sub-task");
            if (item.taskId) throw Error("Use Executor acceptance for submitted sub-task work");
            if (command.dependencies) {
              if (item.taskId || list[index].status !== "pending") throw Error("Use edit_item on unstarted sub-tasks");
              validateDependencies(list,list[index].id,command.dependencies);
              list[index].dependencies = command.dependencies;
            }
            if (command.status) {
              if (!(item.taskId ? ["completed","failed"] : ["pending","done","failed"]).includes(command.status)) throw Error("Invalid status");
              const successful = command.status === "done" || command.status === "completed";
              if (successful && (!["active","in-progress"].includes(list[index].status) || !list[index].report || list[index].unsuccessful || !command.evidence?.trim())) throw Error("Review the executor report and provide acceptance evidence");

              if (!successful) {
                if (!command.evidence?.trim()) throw Error("Record the unmet criterion and supporting evidence");
                if (item.status === "pending" && command.status === "failed") {
                  if (!item.dependencies?.some(id => list.find(other => other.id === id)?.status === "failed")) throw Error("Unexecuted failure requires a failed predecessor");
                } else if (!["active","in-progress"].includes(item.status) || !item.report) throw Error("Review the active executor report");
                else if (!item.taskId && command.status === "failed" && (item.attempts ?? 1) < 4) throw Error("Retries remain");
              }
              item.status = command.status === "pending" && (item.attempts ?? 1) >= 4 ? "failed" : command.status;
              list[index].evidence = command.evidence;
            }
            break;
          case "dispatch":
            if (index < 0 || item.goal || list[index].status !== "pending" || !command.executor) throw Error("Pending plan item and executor required");
            if (list[index].dependencies?.some(id => !done(list.find(item => item.id === id)))) throw Error("Blocked by unfinished predecessor");
            if (item.taskId) {
              if (command.executor!=="char-executor") throw Error("Sub-tasks require an Executor");
              openTask(list,item.taskId).status = "in-progress";
            }
            Object.assign(item,{status:item.taskId ? "in-progress" : "active",attempts:(item.attempts ?? 0)+1,
              ...(item.taskId ? {executorRole:command.executor} : {executor:command.executor}),
              dispatchId:call,report:undefined,unsuccessful:undefined});
            break;
          case "report":
            if (index < 0 || !["active","in-progress"].includes(list[index].status) || list[index].dispatchId !== command.dispatchId || !command.report) throw Error("Report requires the active dispatch");
            list[index].report = command.report;
            item.unsuccessful = command.unsuccessful;
            if (item.taskId) {
              item.workChildId=command.childId;
              item.contextPercent=command.contextPercent;
              if (command.unsuccessful) {
                item.status="failed";
                item.evidence=command.evidence || "Executor stopped or failed before submitting a result";
              } else if (command.childId && typeof command.contextPercent==="number" &&
                         command.contextPercent>=0 && command.contextPercent<=25 &&
                         decisionIsValid(command.decision)) {
                applyDecision(item,command.decision);
              }
            }
            break;
          case "delete":
            if (index < 0 || item.goal || item.taskId || list.some(item => item.dependencies?.includes(command.id!))) throw Error("Unknown item or dependent exists");
            list.splice(index,1);
            break;
          case "clear":
            const legacy = list.filter(item => !item.goal && !item.taskId);
            if (legacy.some(item => !["done","failed"].includes(item.status))) throw Error("Finish outstanding legacy items before clearing");
            if (legacy.length) {
              // Older workspace upgrades made session unique. Repair inside the clear transaction.
              if (db.prepare("SELECT 1 FROM pragma_table_info('summary') WHERE name='session' AND pk=1").get()) {
                db.exec(`
                  ALTER TABLE summary RENAME TO summary_before_upgrade;
                  CREATE TABLE summary (session TEXT, items TEXT NOT NULL);
                  INSERT INTO summary SELECT session,items FROM summary_before_upgrade ORDER BY rowid;
                  DROP TABLE summary_before_upgrade;
                `);
              }
              db.prepare("INSERT INTO summary VALUES (?,?)").run(sessionId,JSON.stringify(legacy));
            }
            list = list.filter(item => item.goal || item.taskId);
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
