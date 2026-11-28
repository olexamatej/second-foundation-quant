import { useEffect, useRef } from "react";
import * as echarts from "echarts/core";
import { BarChart, LineChart } from "echarts/charts";
import { AxisPointerComponent, DataZoomComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
import { useTheme } from "@/lib/app-state";

echarts.use([LineChart, BarChart, GridComponent, TooltipComponent, DataZoomComponent, LegendComponent, MarkLineComponent, AxisPointerComponent, SVGRenderer]);

export type ChartOption = echarts.EChartsCoreOption;

/** Current CSS tokens, read when an option is built (so charts follow light/dark). */
export function palette() {
  const css = getComputedStyle(document.documentElement);
  const v = (name: string) => css.getPropertyValue(name).trim();
  return {
    fg: v("--foreground"),
    muted: v("--muted-foreground"),
    axis: v("--axis"),
    grid: v("--grid"),
    border: v("--border"),
    card: v("--card"),
    popover: v("--popover"),
    accent: v("--accent-line"),
    good: v("--good"),
    bad: v("--bad"),
    warn: v("--warn"),
  };
}
export type Palette = ReturnType<typeof palette>;

/** Shared tooltip look. */
export function tooltipBase(p: Palette) {
  return {
    trigger: "axis",
    backgroundColor: p.popover,
    borderColor: p.border,
    borderWidth: 1,
    padding: [8, 10],
    textStyle: { color: p.fg, fontSize: 12, fontFamily: "IBM Plex Sans Variable, sans-serif" },
    extraCssText: "box-shadow: 0 6px 20px rgba(0,0,0,.12); border-radius: 8px;",
  };
}

/** Renders an option built from the current palette; rebuilds on theme change. */
export function EChart({ build, height, deps, preserveZoom = false }: {
  build: (p: Palette) => ChartOption;
  height: number;
  deps: unknown[];
  preserveZoom?: boolean;
}) {
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);
  const theme = useTheme();

  useEffect(() => {
    if (!el.current) return;
    const c = echarts.init(el.current, undefined, { renderer: "svg" });
    chart.current = c;
    const ro = new ResizeObserver(() => c.resize());
    ro.observe(el.current);
    return () => {
      ro.disconnect();
      c.dispose();
      chart.current = null;
    };
  }, []);

  useEffect(() => {
    try {
      chart.current?.setOption(build(palette()), { notMerge: !preserveZoom });
    } catch (e) {
      console.error("chart render failed", e); // keep the rest of the page alive
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [theme, preserveZoom, ...deps]);

  return <div ref={el} style={{ height }} className="w-full" />;
}
