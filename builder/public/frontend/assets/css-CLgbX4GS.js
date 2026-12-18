const link = document.createElement("link");
link.rel = "stylesheet";
link.href = new URL("./ImageUploadInput~41-D2_0L-bT.css", import.meta.url).href;
await new Promise((resolve) => ((link.onload = link.onerror = resolve), document.head.append(link)));
