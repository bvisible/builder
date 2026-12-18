const link = document.createElement("link");
link.rel = "stylesheet";
link.href = new URL("./LeftPanelTabs~47-B4zXMar1.css", import.meta.url).href;
await new Promise((resolve) => ((link.onload = link.onerror = resolve), document.head.append(link)));
