import { readFileSync } from "node:fs";

export const { roles, types } = JSON.parse(readFileSync(new URL("./communication.json", import.meta.url), "utf8"));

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
