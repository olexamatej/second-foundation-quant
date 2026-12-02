import { useEffect, useRef, useState } from "react";
import { useTheme } from "@/lib/app-state";

// The standalone results page follows the dashboard theme when embedded here.
export function OwnPnlPage() {
  const theme = useTheme();
  const iframe = useRef<HTMLIFrameElement>(null);
  const [height, setHeight] = useState<number>();

  useEffect(() => {
    const frame = iframe.current;
    if (!frame) return;
    let observer: ResizeObserver | undefined;

    function observeContent() {
      observer?.disconnect();
      const content = frame?.contentDocument?.querySelector("main");
      if (!content) return;
      const measure = () => setHeight(content.offsetHeight + 2); // Include the iframe border.
      measure();
      observer = new ResizeObserver(measure);
      observer.observe(content);
    }

    frame.addEventListener("load", observeContent);
    observeContent();
    return () => {
      frame.removeEventListener("load", observeContent);
      observer?.disconnect();
    };
  }, []);

  return (
    <iframe
      ref={iframe}
      title="Výsledek a PnL týmu Bahňáci.cz"
      src={`pnl.html?theme=${theme}`}
      className="block h-[720px] w-full rounded-lg border"
      style={{ height }}
    />
  );
}
