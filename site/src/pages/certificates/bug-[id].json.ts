// What a browser needs to replay one of the famous bugs.
import checks from "../../data/bugs.json";

export const getStaticPaths = () => Object.entries(checks).map(([id, c]) => ({ params: { id }, props: { replay: { bytecode: c.bytecode, trace: c.broken.trace } } }));
export const GET = ({ props }: { props: { replay: unknown } }) => new Response(JSON.stringify(props.replay), { headers: { "Content-Type": "application/json" } });
