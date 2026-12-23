import type { Capabilities } from "../../api/schema";
import type { TourStep } from "./Tour";

interface Screens {
  comparison: () => void;
  decision: () => void;
  records: () => void;
}

/** What each part of a case is for. True for every case, not only for the sample. */
export function caseTour(capabilities: Capabilities, show: Screens): TourStep[] {
  const { live_extraction: live, model_name: model } = capabilities;
  return [
    {
      target: "figures",
      title: "The question this answers",
      text: "A ship waited too long to unload. The first figure is what the trader owes the shipowner. The second is what the buyer pays back. The third stays with the trader, and the sentence below says why.",
      show: show.comparison,
    },
    {
      target: "clocks",
      title: "Two contracts, two clocks",
      text: "Each contract starts counting at its own moment. Hatched is before the start, light is free time and dark is charged time. A red mark shows where only one clock is running.",
      show: show.comparison,
    },
    {
      target: "what-if",
      title: "Ask what would have happened",
      text: "Switch this on and change a time, for example when unloading started. Fixed rules recalculate the result at once. Nothing is saved.",
      show: show.comparison,
    },
    {
      target: "matrix",
      title: "The contracts side by side",
      text: "Terms that differ are marked in red. Select any term, and the Evidence panel shows its sentence on the original page.",
      show: show.comparison,
    },
    {
      target: "review",
      title: "A person decides",
      text: live
        ? "Here the explainer agent, an AI model, can describe the result. Any text with an amount that was not calculated is thrown away. Only a person can record a decision."
        : "Here the app explains the result in words. Only a person can record a decision, and it is kept with its reason.",
      show: show.decision,
    },
    {
      target: "agreements",
      title: live ? "Where the reader agent works" : "Where contracts come in",
      text: live
        ? `Open a contract, and the reader agent (${model ?? "an AI model"}) can propose its terms, with a quote for each. It never calculates, and nothing counts until a person approves it.`
        : "Open a contract, and wording rules can propose its terms, with a quote for each. Nothing counts until a person approves it.",
      show: show.records,
    },
    {
      target: "guide",
      title: "Come back to this at any time",
      text: "Tour starts this walk again. About explains the whole project and who does what. A question mark explains the words beside it.",
      show: show.comparison,
    },
  ];
}
