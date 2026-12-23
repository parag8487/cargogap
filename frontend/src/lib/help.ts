/** Shipping words and parts of the screen in plain language, for readers new to the subject. */

export const HELP = {
  owed: {
    title: "Charter demurrage owed",
    text: "What the trader pays the shipowner because unloading took longer than the ship’s contract allows. The daily charge for waiting is called demurrage.",
  },
  recoverable: {
    title: "Recoverable under the sale",
    text: "The part of that cost the trader can pass on to the buyer under the sale contract.",
  },
  exposure: {
    title: "Potential uncovered exposure",
    text: "The part that stays with the trader: the first amount minus the second, and never less than zero. It is a modeled result, not a claim.",
  },
  clocks: {
    title: "The two clocks",
    text: "Each contract counts time with its own clock. Hatched means it has not started, light means free time, and dark means time that is charged by the day. Hours count from the notice of readiness (NOR), the ship’s message that it has arrived and is ready to unload.",
  },
  whatIf: {
    title: "What-if",
    text: "Change or remove a time to see what the result would have been. The same fixed rules recalculate it, and nothing is saved.",
  },
  applicability: {
    title: "Discharge demurrage",
    text: "Whether this contract charges for waiting at the port where the cargo is unloaded.",
  },
  rate: {
    title: "Rate",
    text: "The charge for each day of waiting. Part of a day is charged in proportion.",
  },
  time: {
    title: "Allowed time",
    text: "The free hours for unloading. Charging starts when they are used up. Contracts call this laytime.",
  },
  start: {
    title: "Clock starts at",
    text: "When the free hours begin: a number of hours after the notice of readiness (NOR), or when unloading starts if that is earlier.",
  },
  version: {
    title: "Version in force",
    text: "The version that counts. A draft, or an amendment that nobody has accepted, changes nothing.",
  },
  cited: {
    title: "Evidence",
    text: "How many of the terms point to the paragraph they were taken from.",
  },
  events: {
    title: "Port events",
    text: "What happened at the port and when, taken from the port’s log, called the statement of facts. NOR is the notice of readiness. IDD is the range of days agreed for unloading.",
  },
  propose: {
    title: "Propose terms",
    text: "Two helpers can fill in the form. Wording rules look for phrases they know and use no AI. The reader agent is an AI model that reads the whole document and quotes a paragraph for every value. Both only propose.",
  },
  inForce: {
    title: "Is this version in force?",
    text: "A person decides whether both sides accepted this document. Until then it cannot change the result.",
  },
} as const;

export type HelpTopic = keyof typeof HELP;
