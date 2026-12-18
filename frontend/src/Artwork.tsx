import { useState } from "react";
import { Pause, Play } from "lucide-react";
import TouchArt from "../TouchArt";

export default function Artwork({ role }: { role: string }) {
  const [paused, setPaused] = useState(false);
  return (
    <div className={"artwork " + role}>
      <TouchArt lender={role === "lender"} paused={paused} />
      <button
        type="button"
        aria-label={paused ? "Resume animation" : "Pause animation"}
        onClick={() => setPaused(!paused)}
      >
        {paused ? <Play size={15} /> : <Pause size={15} />}
      </button>
    </div>
  );
}
