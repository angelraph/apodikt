import { replay } from "./evm";
onmessage = async (e: MessageEvent) => {
  try {
    const start = performance.now();
    const end = await replay(e.data.bytecode, e.data.trace, e.data.skip, (row) => postMessage({ row }));
    postMessage({ end, ms: performance.now() - start });
  } catch (err) {
    postMessage({ error: String(err) });
  }
};
