import { useEffect, useId, useState } from "react";
import mermaid from "mermaid";

mermaid.initialize({
  startOnLoad: false,
  theme: "dark",
  securityLevel: "loose",
  flowchart: { curve: "basis", htmlLabels: true },
  suppressErrorRendering: true,
});

function sanitizeMermaidCode(raw: string): string {
  return raw
    .replace(/\\"/g, '"')
    .replace(/\\n/g, "\n")
    .trim();
}

export function MermaidBlock({ code }: { code: string }) {
  const rawId = useId().replace(/:/g, "");
  const [svg, setSvg] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    const cleaned = sanitizeMermaidCode(code);
    const renderId = `mmd-${rawId}`;
    mermaid
      .render(renderId, cleaned)
      .then((res) => {
        if (!cancelled) setSvg(res.svg);
      })
      .catch((err) => {
        document.getElementById(`d${renderId}`)?.remove();
        document.getElementById(renderId)?.remove();
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [code, rawId]);

  if (error) {
    return (
      <pre className="bg-slate-950 border border-slate-800 rounded-lg p-3 text-xs font-mono text-amber-300 overflow-x-auto">
        {code}
      </pre>
    );
  }

  if (!svg) {
    return <div className="text-xs text-slate-400 py-2">Rendering workflow diagram...</div>;
  }

  return (
    <div
      className="my-2 p-3 rounded-xl bg-slate-950 border border-slate-800 overflow-x-auto [&_svg]:max-w-full [&_svg]:h-auto"
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}
