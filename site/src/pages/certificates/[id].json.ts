import type { APIRoute } from "astro";
import { certified, slug, tasks } from "../../data/tasks";

const sorted = (v: any): any => Array.isArray(v) ? v.map(sorted)
  : v && typeof v === "object" ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, sorted(v[k])])) : v;
export const getStaticPaths = () => tasks.filter(certified).map((t) => ({ params: { id: slug(t) }, props: { cert: t.certificate } }));
export const GET: APIRoute = ({ props }) => new Response(JSON.stringify(sorted(props.cert)));
