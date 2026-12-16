<!-- //// Neoffice — added file (no upstream equivalent): the direct address of what is on screen, to copy. -->
<template>
	<div class="nse-linkbox">
		<Icon name="link" />
		<span class="nse-linkbox-path" :title="path">{{ path }}</span>
		<button type="button" class="nse-iconbutton" :aria-label="__('Copy the link')" @click="copy">
			<Icon :name="copied ? 'check' : 'copy'" />
		</button>
	</div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import Icon from "./Icon.vue";
import { pathFor, type Tab } from "./paths";
import { __ } from "./translate";

const props = defineProps<{ tab: Tab; element: string }>();
const copied = ref(false);

// the host's address up to /site/ (/builder/dashboard or /commera/storefront), then the place
const path = computed(() => {
	const [base] = window.location.pathname.split("/site/");
	return `${base}/site/${pathFor(props.tab, props.element).join("/")}`;
});

async function copy() {
	await navigator.clipboard.writeText(window.location.origin + path.value);
	copied.value = true;
	window.setTimeout(() => (copied.value = false), 2000);
}
</script>
