function pascal(name: string): string {
  return name
    .replace(/[^a-zA-Z0-9]+/g, "_")
    .split("_")
    .filter(Boolean)
    .map((s) => s.charAt(0).toUpperCase() + s.slice(1))
    .join("") || "Item";
}

function camel(name: string): string {
  const p = pascal(name);
  return p.charAt(0).toLowerCase() + p.slice(1);
}

function snake(name: string): string {
  return name
    .replace(/([a-z0-9])([A-Z])/g, "$1_$2")
    .replace(/[^a-zA-Z0-9]+/g, "_")
    .toLowerCase() || "item";
}

type Lang = "ts" | "java" | "csharp" | "go" | "python";

interface TypeHint {
  ts: string;
  java: string;
  csharp: string;
  go: string;
  python: string;
}

function hintFromValue(value: unknown, name: string, bag: Map<string, string>, lang: Lang): TypeHint {
  if (value === null || value === undefined) {
    return { ts: "unknown", java: "Object", csharp: "object", go: "interface{}", python: "Any" };
  }
  if (typeof value === "string") return { ts: "string", java: "String", csharp: "string", go: "string", python: "str" };
  if (typeof value === "boolean") return { ts: "boolean", java: "Boolean", csharp: "bool", go: "bool", python: "bool" };
  if (typeof value === "number") {
    const intLike = Number.isInteger(value);
    return {
      ts: "number",
      java: intLike ? "Long" : "Double",
      csharp: intLike ? "long" : "double",
      go: intLike ? "int64" : "float64",
      python: intLike ? "int" : "float",
    };
  }
  if (Array.isArray(value)) {
    const inner = hintFromValue(value[0], name.replace(/s$/, "") || "Item", bag, lang);
    return {
      ts: `${inner.ts}[]`,
      java: `List<${inner.java}>`,
      csharp: `List<${inner.csharp}>`,
      go: `[]${inner.go}`,
      python: `list[${inner.python}]`,
    };
  }
  if (typeof value === "object") {
    const typeName = pascal(name);
    emitObject(value as Record<string, unknown>, typeName, bag, lang);
    return { ts: typeName, java: typeName, csharp: typeName, go: typeName, python: typeName };
  }
  return { ts: "unknown", java: "Object", csharp: "object", go: "interface{}", python: "Any" };
}

function emitObject(obj: Record<string, unknown>, typeName: string, bag: Map<string, string>, lang: Lang) {
  if (bag.has(typeName)) return;
  bag.set(typeName, "");
  const fields = Object.entries(obj).map(([key, val]) => {
    const hint = hintFromValue(val, key, bag, lang);
    return { key, hint };
  });

  let block = "";
  if (lang === "ts") {
    block = `export interface ${typeName} {\n${fields.map((f) => `  ${f.key}: ${f.hint.ts};`).join("\n")}\n}`;
  } else if (lang === "java") {
    block = `public class ${typeName} {\n${fields.map((f) => `    private ${f.hint.java} ${camel(f.key)};`).join("\n")}\n}`;
  } else if (lang === "csharp") {
    block = `public class ${typeName}\n{\n${fields.map((f) => `    public ${f.hint.csharp} ${pascal(f.key)} { get; set; }`).join("\n")}\n}`;
  } else if (lang === "go") {
    block = `type ${typeName} struct {\n${fields.map((f) => `    ${pascal(f.key)} ${f.hint.go} \`json:"${f.key}"\``).join("\n")}\n}`;
  } else {
    block = `class ${typeName}:\n${fields.length ? fields.map((f) => `    ${snake(f.key)}: ${f.hint.python}`).join("\n") : "    pass"}`;
  }
  bag.set(typeName, block);
}

export function jsonToCode(jsonText: string, lang: Lang, rootName = "Root"): string {
  const value = JSON.parse(jsonText);
  const bag = new Map<string, string>();
  const root = Array.isArray(value) ? (value[0] ?? {}) : value;
  if (!root || typeof root !== "object") {
    throw new Error("根节点需要是对象或对象数组");
  }
  emitObject(root as Record<string, unknown>, pascal(rootName), bag, lang);
  const header: Record<Lang, string> = {
    ts: "",
    java: "",
    csharp: "using System;\nusing System.Collections.Generic;\n",
    go: "package model\n",
    python: "from typing import Any\n",
  };
  return [header[lang], ...Array.from(bag.values()).filter(Boolean).reverse()].filter(Boolean).join("\n\n");
}
