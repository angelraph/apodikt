import type { APIRoute } from "astro";
import { breaks, slug } from "../../data/tasks";

// What the browser needs to replay a break. Loaded only when someone asks for it.
export const getStaticPaths = () => breaks.map((t) => ({ params: { id: slug(t) }, props: { t } }));
export const GET: APIRoute = ({ props: { t } }) => new Response(JSON.stringify({ bytecode: t.bytecode, trace: t.certificate.trace }));
