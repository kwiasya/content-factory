export type EpisodeLayers = "all" | "picture" | "plate";

export type LayerPlan = { transitions: boolean; cards: boolean; captions: boolean; debug: { actors: boolean; fx: boolean } | undefined };

export const episodeLayers = (layers: EpisodeLayers): LayerPlan => {
  if (layers === "plate") return { transitions: false, cards: false, captions: false, debug: { actors: false, fx: false } };
  const all = layers === "all";
  return { transitions: true, cards: all, captions: all, debug: undefined };
};
