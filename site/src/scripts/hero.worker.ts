import { engine } from "./strands";

let update: ReturnType<typeof engine> = null;
onmessage = ({ data }) => {
  if (data.canvas) update = engine(data.canvas, data.setup, (what) => postMessage(what));
  else update?.(data);
};
