<!-- //// Neoffice — added file (no upstream equivalent): Builder's door to the site editor, the bundle the shop mounts too
//// (builder/public/site_editor/site-editor.js). -->
<template>
	<div class="flex h-full min-h-0 w-full flex-col overflow-auto">
		<div ref="host" />
		<p v-if="failed" class="p-6 text-base text-ink-gray-6">
			{{ __("The site editor could not open. Reload the page.") }}
		</p>
	</div>
</template>

<script setup lang="ts">
import type { DashboardItemProps } from "@/components/DashboardItems";
import type { Boot } from "@/site-editor";
import { __ } from "@/translation";
import { call } from "frappe-ui";
import { onBeforeUnmount, onMounted, ref, watch } from "vue";

const props = defineProps<DashboardItemProps>();
const host = ref<HTMLElement>();
const failed = ref(false);
let editor: { update(path: string[]): void; unmount(): void } | undefined;
let gone = false;

const loadBundle = (src: string) =>
	new Promise<void>((resolve, reject) => {
		if (window.NeoSiteEditor) return resolve();
		const script = document.createElement("script");
		script.src = src;
		script.onload = () => resolve();
		script.onerror = () => {
			script.remove();
			reject(new Error(src));
		};
		document.head.appendChild(script);
	});

onMounted(async () => {
	try {
		const boot = (await call("builder.site_editor.api.boot")) as Boot;
		if (!boot.asset_url) throw new Error("the site editor is not built on this server");
		await loadBundle(boot.asset_url);
		if (gone || !host.value) return;
		editor = window.NeoSiteEditor?.mount(host.value, { path: props.path, navigate: props.navigate, boot });
	} catch (error) {
		console.error("[site editor]", error);
		failed.value = true;
	}
});

watch(
	() => props.path,
	(path) => editor?.update(path),
);

onBeforeUnmount(() => {
	gone = true;
	editor?.unmount();
});
</script>
