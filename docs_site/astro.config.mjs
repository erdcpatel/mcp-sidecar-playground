import { defineConfig } from "astro/config";
import starlight from "@astrojs/starlight";

export default defineConfig({
  site: "https://erdcpatel.github.io",
  base: "/mcp-sidecar-playground",
  integrations: [
    starlight({
      title: "MCP Sidecar Playground",
      description:
        "A 100% local learning playground for MCP, FastMCP, LangGraph, DeepAgents, and Ollama.",
      social: {
        github: "https://github.com/erdcpatel/mcp-sidecar-playground",
      },
      customCss: ["./src/styles/custom.css"],
      components: {
        Footer: "./src/components/Footer.astro",
      },
      sidebar: [
        { label: "Home", link: "/" },
        {
          label: "Learning Path",
          items: [
            { label: "Lesson 0: Mental Model", slug: "lessons/lesson-0-mental-model" },
            { label: "Lesson 1: MCP Primitives", slug: "lessons/lesson-1-mcp-primitives" },
            { label: "Lesson 2: Transports & JSON-RPC", slug: "lessons/lesson-2-transports" },
            { label: "Lesson 3: FastMCP Sidecars", slug: "lessons/lesson-3-fastmcp-sidecar" },
            { label: "Lesson 4: Agent Orchestrators", slug: "lessons/lesson-4-agent-orchestrator" },
            { label: "Lesson 5: UI & SSE Streaming", slug: "lessons/lesson-5-ui-and-streaming" },
            { label: "Lesson 6: Design Blueprint", slug: "lessons/lesson-6-design-blueprint" },
          ],
        },
        {
          label: "Architecture & Guides",
          items: [
            { label: "System Architecture", slug: "architecture" },
            { label: "Agent Architecture", slug: "agent-architecture" },
            { label: "Request Lifecycle", slug: "request-lifecycle" },
            { label: "MCP Concepts", slug: "mcp-concepts" },
            { label: "Use Case: Multi-Server Healing", slug: "usecase-multi-server-self-healing" },
            { label: "Use Case: DoD Regression", slug: "usecase-dod-regression" },
            { label: "Use Case: Trade Version Re-Runs", slug: "usecase-trade-version-rerun" },
            { label: "Repository Map", slug: "repo-map" },
          ],
        },
        {
          label: "Demo & Reference",
          items: [
            { label: "Demo & Validation Guide", slug: "demo-guide" },
            { label: "Supported Queries", slug: "supported-queries" },
          ],
        },
      ],
    }),
  ],
});
