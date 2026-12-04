import { readFileSync } from "node:fs";

export const { characters, types } = JSON.parse(readFileSync(new URL("./communication.json", import.meta.url), "utf8"));

export const roles = Object.fromEntries(characters.map(name => [
  "char-" + name,
  JSON.parse(readFileSync(new URL("../../characters/" + name + "/role.json", import.meta.url), "utf8"))
]));

function matches(value, schema) {
  if (typeof schema === "string") return typeof value === schema;
  if (Array.isArray(schema)) return Array.isArray(value) && value.every(item => matches(item, schema[0]));
  return value !== null && typeof value === "object" && !Array.isArray(value)
    && Object.keys(value).length === Object.keys(schema).length
    && Object.entries(schema).every(([key, child]) => Object.hasOwn(value, key) && matches(value[key], child));
}

export function delivery(role, instances) {
  if (!Object.hasOwn(roles, role) || !Array.isArray(instances)) throw Error("Invalid recipient or instances");
  for (const instance of instances) {
    if (!instance || !roles[role].accept.includes(instance.type)
        || !matches(instance.value, types[instance.type])) throw Error("Invalid instance for recipient");
  }
  return {
    select(index, path, targetType) {
      if (!Number.isSafeInteger(index) || !Object.hasOwn(instances, index)) throw Error("Unknown instance");
      let value = instances[index].value;
      for (const key of path) {
        if (!value || typeof value !== "object" || !Object.hasOwn(value, key)) throw Error("Unknown instance path");
        value = value[key];
      }
      if (!Object.hasOwn(types, targetType) || !matches(value, types[targetType])) throw Error("Incompatible target type");
      return structuredClone(value);
    }
  };
}


export function selectInstance(role, inbox, assignedCount, index, path, targetType) {
  if (!Number.isSafeInteger(index) || !Object.hasOwn(inbox, index)) throw Error("Unknown instance index");
  const recipient = index < assignedCount ? role : "char-main";
  return delivery(recipient, [inbox[index]]).select(0, path, targetType);
}

export function assignmentProfile(role, instances) {
  const declarations = roles[role]?.assignments ?? {};
  const selected = instances.filter(item => Object.hasOwn(declarations, item.type));
  if (selected.length > 1) throw Error("Assignment requires exactly one context");
  return selected.length ? declarations[selected[0].type] : undefined;
}

export function validateAssignment(role, instances, requiredTypes) {
  const profile = assignmentProfile(role, instances);
  const permitted = profile?.reservedTypes ?? profile?.requiredTypes ?? [];
  for (const [recipient, declaration] of Object.entries(roles)) {
    for (const [input, context] of Object.entries(declaration.assignments ?? {})) {
      const missing = requiredTypes.find(type => !permitted.includes(type)
        && (context.reservedTypes ?? context.requiredTypes).includes(type));
      if (missing) throw Error("To request " + missing + ", assign " + recipient + " with a " + input + " instance.");
    }
  }
  const alternatives = profile?.alternativeTypes;
  if (alternatives && (new Set(requiredTypes).size > 1 || requiredTypes.some(name => !alternatives.includes(name)))) {
    throw Error("Choose one of " + alternatives.join(" or ") + ", or omit requiredTypes to let the child decide.");
  }
  if (profile && !alternatives && requiredTypes.some(type => !profile.requiredTypes.includes(type))) {
    throw Error("This assignment returns only " + profile.requiredTypes.join(", ") + ". Remove the extra required types.");
  }
  return profile;
}

export function validateChildDelivery(role, assignment, instances) {
  delivery("char-main", instances);
  const profile = assignmentProfile(role, assignment.instances ?? []);
  const required = new Set([...(assignment.requiredTypes ?? []), ...(profile?.requiredTypes ?? [])]);
  const present = new Set(instances.map(item => item.type));
  const interrupted = instances.length === 1 && instances[0].type === profile?.interruptType;
  if (!interrupted) {
    for (const type of required) if (!present.has(type)) throw Error("Required instance missing");
  }
  for (const declaration of Object.values(roles)) {
    for (const context of Object.values(declaration.assignments ?? {})) {
      for (const type of context.reservedTypes ?? context.requiredTypes) {
        if (present.has(type) && !(profile?.reservedTypes ?? profile?.requiredTypes ?? []).includes(type)) throw Error("Delivery requires an explicitly assigned context");
      }
    }
  }
}

export function parseChildResult(role, text) {
  const result = JSON.parse(text);
  if (!Array.isArray(result) || result.length !== 2 || typeof result[0] !== "boolean" ||
      (role === "char-reviewer" && result[0])) throw Error("Invalid child result");
  return result;
}
