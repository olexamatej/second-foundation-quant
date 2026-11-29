import { useContext } from "react";
import { ThemeContext } from "@/lib/app-state";

// Our team's PnL through the scoreboard freeze. The page itself is public/pnl.html (data from
// api/own-pnl); here it is embedded so the tab follows the dashboard theme.
export function OwnPnlPage() {
  const theme = useContext(ThemeContext);
  return (
    <iframe
      title="Naše PnL"
      src={`pnl.html?embed=1&theme=${theme}`}
      className="h-[calc(100vh-8rem)] min-h-[720px] w-full rounded-lg border"
    />
  );
}
