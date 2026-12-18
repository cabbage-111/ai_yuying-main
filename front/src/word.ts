import { BlobWriter, TextReader, ZipWriter } from "@zip.js/zip.js";

function paragraph(text: string, size = 23, color = "253830", bold = false) {
  const content = text
    .replace(/[^\t\n\r\x20-\uD7FF\uE000-\uFFFD\u{10000}-\u{10FFFF}]/gu, "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .split(/\r?\n|\r/)
    .map((line) => `<w:t xml:space="preserve">${line}</w:t>`)
    .join("<w:br/>");
  return `<w:p><w:pPr>${bold ? "<w:keepNext/>" : ""}<w:spacing w:before="${bold ? 220 : 0}" w:after="100" w:line="340"/></w:pPr>
    <w:r><w:rPr>${bold ? "<w:b/>" : ""}<w:color w:val="${color}"/><w:sz w:val="${size}"/></w:rPr>${content}</w:r></w:p>`;
}

export async function saveWord(
  title: string,
  date: string,
  turns: { label: string; question: string; answer?: string }[],
) {
  const zip = new ZipWriter(
    new BlobWriter(
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
  );
  const add = (name: string, xml: string) => zip.add(name, new TextReader(xml));
  await add(
    "[Content_Types].xml",
    `<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
    <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
    <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>`,
  );
  await add(
    "_rels/.rels",
    `<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
    <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>`,
  );
  const body = turns
    .map(
      ({ label, question, answer }) =>
        paragraph(label, 24, "187564", true) +
        paragraph(question) +
        paragraph("专家回答", 23, "344840", true) +
        paragraph(answer ?? "未回答"),
    )
    .join("");
  await add(
    "word/document.xml",
    `<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>
    ${paragraph(title, 36, "183F36", true)}${paragraph(date, 20, "566860")}${body}
    <w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1300" w:right="1350" w:bottom="1300" w:left="1350" w:header="700" w:footer="700" w:gutter="0"/></w:sectPr>
    </w:body></w:document>`,
  );
  const url = URL.createObjectURL(await zip.close());
  const link = document.createElement("a");
  link.href = url;
  link.download = title + ".docx";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
