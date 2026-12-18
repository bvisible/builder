const link = document.createElement("link");
link.rel = "stylesheet";
link.href = new URL("./Dropdown~22-V8VKVGHU.css", import.meta.url).href;
await new Promise((resolve) => ((link.onload = link.onerror = resolve), document.head.append(link)));
