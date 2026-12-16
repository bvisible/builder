<!-- //// Neoffice — added file (no upstream equivalent): the few line icons of the site editor, drawn in place so that the
//// bundle needs nothing from its host. Paths from Lucide (ISC licence). -->
<template>
	<svg
		class="nse-icon"
		viewBox="0 0 24 24"
		fill="none"
		stroke="currentColor"
		stroke-width="1.6"
		stroke-linecap="round"
		stroke-linejoin="round"
		aria-hidden="true">
		<path :d="PATHS[name]" />
	</svg>
</template>

<script setup lang="ts">
const PATHS = {
	grip: "M9 6h.01M9 12h.01M9 18h.01M15 6h.01M15 12h.01M15 18h.01",
	down: "m6 9 6 6 6-6",
	right: "m9 6 6 6-6 6",
	more: "M5 12h.01M12 12h.01M19 12h.01",
	plus: "M12 5v14M5 12h14",
	close: "M18 6 6 18M6 6l12 12",
	search: "M21 21l-4.3-4.3M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Z",
	check: "M20 6 9 17l-5-5",
	copy: "M9 9h11v11H9zM5 15H4V4h11v1",
	link: "M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7",
	external: "M15 3h6v6M10 14 21 3M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6",
	page: "M15 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7zM14 3v5h5M9 13h6M9 17h6",
	globe: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM3 12h18M12 3a14 14 0 0 1 0 18 14 14 0 0 1 0-18Z",
	title: "M5 6V4h14v2M12 4v16M9 20h6",
	tag: "M12.6 2.6 21 11a2 2 0 0 1 0 2.8L13.8 21a2 2 0 0 1-2.8 0l-8.4-8.4V4a1.4 1.4 0 0 1 1.4-1.4zM7.5 7.5h.01",
	box: "m21 8-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8",
	folder: "M20 10H12l-2-2H4v12h16zM4 8V4h6l2 2",
	upload: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12",
	heading: "M6 12h12M6 20V4M18 20V4",
	bold: "M14 12a4 4 0 0 0 0-8H6v8M15 20a4 4 0 0 0 0-8H6v8Z",
	italic: "M19 4h-9M14 20H5M15 4 9 20",
	list: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01",
} as const;

export type IconName = keyof typeof PATHS;

defineProps<{ name: IconName }>();
</script>
