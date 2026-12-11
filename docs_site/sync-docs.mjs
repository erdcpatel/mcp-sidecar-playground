import fs from "node:fs";
import path from "node:path";

const SRC_DOCS = path.resolve("../docs");
const DEST_DOCS = path.resolve("./src/content/docs");

fs.rmSync(DEST_DOCS, { recursive: true, force: true });
fs.mkdirSync(DEST_DOCS, { recursive: true });

function convertAdmonitions(md) {
  // Convert MkDocs `!!! type "Title"` + 4-space indented body into Starlight `:::type[Title]`
  const lines = md.split("\n");
  const out = [];
  let inAdmonition = false;

  for (const line of lines) {
    const startMatch = line.match(/^!!!\s+(\w+)\s+"([^"]+)"\s*$/);
    if (startMatch) {
      if (inAdmonition) out.push(":::");
      out.push(`:::${startMatch[1]}[${startMatch[2]}]`);
      inAdmonition = true;
      continue;
    }
    if (inAdmonition) {
      if (line.startsWith("    ")) {
        out.push(line.slice(4));
        continue;
      }
      if (line.trim() === "") {
        out.push("");
        continue;
      }
      out.push(":::");
      inAdmonition = false;
    }
    out.push(line);
  }
  if (inAdmonition) out.push(":::");
  return out.join("\n");
}

function processMarkdown(raw, relPath) {
  let body = convertAdmonitions(raw);

  // Extract first H1 for Starlight frontmatter title
  const h1Match = body.match(/^#\s+(.+)$/m);
  const title = h1Match ? h1Match[1].trim().replace(/"/g, '\\"') : path.basename(relPath, ".md");
  if (h1Match) {
    body = body.replace(/^#\s+.+\n+/, "");
  }

  // Rewrite relative `.md` links to Starlight base-relative or clean routes
  body = body.replace(/\]\(([^)]+)\.md(#[^)]+)?\)/g, (_m, target, hash = "") => {
    const clean = target.replace(/^\.\//, "");
    if (clean.startsWith("../")) {
      return `](/mcp-sidecar-playground/${clean.replace(/^\.\.\//, "")}/${hash})`;
    }
    if (relPath.startsWith("lessons/")) {
      return `](/mcp-sidecar-playground/lessons/${clean}/${hash})`;
    }
    return `](/mcp-sidecar-playground/${clean}/${hash})`;
  });

  if (relPath === "index.md") {
    return `---\ntitle: "${title}"\ntemplate: splash\nhero:\n  tagline: A 100% local learning playground for MCP, FastMCP, LangGraph, DeepAgents, and Ollama.\n  actions:\n    - text: Start Learning Path\n      link: /mcp-sidecar-playground/lessons/lesson-0-mental-model/\n      icon: right-arrow\n    - text: System Architecture\n      link: /mcp-sidecar-playground/architecture/\n      variant: minimal\n---\n\n${body}`;
  }

  return `---\ntitle: "${title}"\n---\n\n${body}`;
}

function walk(dir, relBase = "") {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const srcPath = path.join(dir, entry.name);
    const relPath = relBase ? `${relBase}/${entry.name}` : entry.name;
    const destPath = path.join(DEST_DOCS, relPath);

    if (entry.isDirectory()) {
      fs.mkdirSync(destPath, { recursive: true });
      walk(srcPath, relPath);
    } else if (entry.name.endsWith(".md")) {
      const raw = fs.readFileSync(srcPath, "utf-8");
      fs.writeFileSync(destPath, processMarkdown(raw, relPath), "utf-8");
    } else {
      fs.copyFileSync(srcPath, destPath);
    }
  }
}

walk(SRC_DOCS);
console.log("Synced docs/ -> docs_site/src/content/docs/");
