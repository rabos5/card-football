// Shared UI state. Game state is only ever replaced wholesale by the latest
// server "state" message; everything else here is local UI state.
export const ui = {
  session: null, // {code, player_id, token, away?}
  state: null, // latest server view
  selected: null, // selected hand card id (local only, never sent)
  selectedSlot: null, // selected table slot (local only)
  faceDown: false, // "Play face down" toggle
  sortBy: null, // last sort chosen here: "suit" | "rank"
  sortDesc: false,
  aceHigh: true,
  localHand: null, // optimistic hand order after a drag, until the next state
  seatPreview: null, // live seat order while the host drags in the Seating dialog
  drag: null, // active drag, if any
  pendingRender: false,
  justDragged: false,
  lastLogSeq: null,
  chat: [],
  unread: 0,
  dealN: 5,
  chatOpen: false,
};
