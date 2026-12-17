import { ZipReader, BlobReader, BlobWriter, TextWriter } from "@zip.js/zip.js";
import { XMLParser, XMLValidator } from "fast-xml-parser";
export type Block = {
  tag: string;
  text?: string;
  image?: Blob;
  children?: Block[];
};
const invalid = "文档损坏或已加密";
async function parse(file: File) {
  const zip = new ZipReader(new BlobReader(file), {
    useWebWorkers: false,
    checkSignature: true,
  });
  let size = 0,
    count = 0;
  const entries = new Map();
  for await (const entry of zip.getEntriesGenerator()) {
    if (++count > 1500 || (size += entry.uncompressedSize) > 64 * 1024 * 1024)
      throw Error("解压体积或条目数超限");
    if (entry.encrypted) throw Error(invalid);
    if (!entry.directory) entries.set(entry.filename, entry);
  }
  const xml = async (path: string) => {
    const str = await entries.get(path)?.getData(new TextWriter());
    if (!str || /<!DOCTYPE/i.test(str) || XMLValidator.validate(str) !== true)
      throw Error(invalid);
    return new XMLParser({
      ignoreAttributes: false,
      removeNSPrefix: true,
      preserveOrder: true,
      trimValues: false,
      parseTagValue: false,
    }).parse(str);
  };
  const body = (await xml("word/document.xml"))
    .find((x: any) => x.document)
    ?.document.find((x: any) => x.body)?.body;
  if (!body) throw Error(invalid);
  const paths = new Map();
  if (entries.has("word/_rels/document.xml.rels"))
    for (const r of (await xml("word/_rels/document.xml.rels")).find(
      (x: any) => x.Relationships,
    )?.Relationships || []) {
      const a = r[":@"];
      if (a && a["@_TargetMode"] !== "External")
        paths.set(a["@_Id"], a["@_Target"]?.replace(/^\/word\//, ""));
    }
  let partial = false,
    visible = false;
  async function walk(nodes: any[]): Promise<Block[]> {
    const out: Block[] = [];
    for (const node of nodes) {
      const k = Object.keys(node)[0],
        v = node[k],
        a = node[":@"];
      if (k === "t" || k === "tab" || k === "br") {
        const text =
          k === "t" ? String(v[0]?.["#text"] ?? "") : k === "tab" ? "\t" : "\n";
        if (text.trim()) visible = true;
        out.push({ tag: "text", text });
      } else if (k === "blip" || k === "imagedata") {
        const path = paths.get(a?.["@_embed"] || a?.["@_id"]);
        let image;
        try {
          if (/^media\/.+\.(png|jpe?g)$/i.test(path)) {
            image = await entries
              .get("word/" + path)
              .getData(
                new BlobWriter(/png$/i.test(path) ? "image/png" : "image/jpeg"),
              );
            const bitmap = await createImageBitmap(image);
            bitmap.close();
          }
        } catch {
          image = undefined;
        }
        if (!image) partial = true;
        visible = true;
        out.push({ tag: "image", image });
      } else if (
        Array.isArray(v) &&
        !["Fallback", "del", "pPr", "rPr"].includes(k)
      ) {
        const children = await walk(v);
        if (["p", "tbl", "tr", "tc"].includes(k)) {
          const style = v.find((x) => x.pPr)?.pPr.find((x: any) => x.pStyle)?.[
            ":@"
          ]?.["@_val"];
          out.push({
            tag:
              k === "p" && /^(heading|title|标题|[1-6]$)/i.test(style)
                ? "heading"
                : k,
            children,
          });
        } else out.push(...children);
      }
    }
    return out;
  }
  const blocks = await walk(body);
  await zip.close();
  if (!visible) throw Error("无可预览内容");
  return { blocks, status: partial ? "部分解析" : "可预览" };
}
self.onmessage = ({ data }) =>
  parse(data)
    .then((result) => self.postMessage(result))
    .catch((e) =>
      self.postMessage({
        error: ["解压体积或条目数超限", "无可预览内容"].includes(e.message)
          ? e.message
          : invalid,
      }),
    );
