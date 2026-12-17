<!-- //// Neoffice — added file (no upstream equivalent): the frame of the site editor, the same in Builder and in the shop. -->
<template>
	<section class="nse-frame">
		<header class="nse-head">
			<h1 class="nse-title">
				{{ __("Site") }}
				<span class="nse-sep">›</span>
				{{ current.label }}
			</h1>
			<p class="nse-line">{{ current.line }}</p>
		</header>
		<nav class="nse-tabs" :aria-label="__('Parts of the site')">
			<button
				v-for="tab in tabs"
				:key="tab.name"
				type="button"
				class="nse-tab"
				:aria-current="tab.name === place.tab ? 'page' : undefined"
				@click="open(tab.name)">
				{{ tab.label }}
			</button>
		</nav>
		<div class="nse-body" :data-tab="place.tab" :data-element="place.element">
			<MenusTab v-if="place.tab === 'menus'" :element="place.element" :call="call" :navigate="navigate" />
			<FooterTab
				v-else-if="place.tab === 'footer'"
				:element="place.element"
				:call="call"
				:upload="upload"
				:navigate="navigate" />
			<AppearanceTab v-else-if="place.tab === 'appearance'" :call="call" :upload="upload" />
			<PagesTab v-else :element="place.element" :call="call" :navigate="navigate" />
		</div>
	</section>
</template>

<script setup lang="ts">
import { computed } from "vue";
import type { Call, Upload } from "./api";
import AppearanceTab from "./AppearanceTab.vue";
import FooterTab from "./FooterTab.vue";
import MenusTab from "./MenusTab.vue";
import PagesTab from "./PagesTab.vue";
import { parsePath, pathFor, type Tab } from "./paths";
import { __ } from "./translate";

const props = defineProps<{
	state: { path: string[] };
	call: Call;
	upload: Upload;
	navigate: (path: string[], options?: { replace?: boolean }) => void;
}>();

const tabs: { name: Tab; label: string; line: string }[] = [
	{ name: "menus", label: __("Menus"), line: __("The links at the top of your site.") },
	{ name: "footer", label: __("Footer"), line: __("The columns and links at the bottom of every page.") },
	{
		name: "appearance",
		label: __("Appearance"),
		line: __("Your logo, colours and fonts, on your whole site."),
	},
	{
		name: "pages",
		label: __("Information pages"),
		line: __("About, contact, legal notices and sales terms."),
	},
];

const place = computed(() => parsePath(props.state.path));
const current = computed(() => tabs.find((tab) => tab.name === place.value.tab) ?? tabs[0]);
const open = (tab: Tab) => props.navigate(pathFor(tab));
</script>
