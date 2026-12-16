<!-- //// Neoffice — added file (no upstream equivalent): what an entry opens. The kinds come from the server (each app
//// declares its own), so the shop's categories and products show up without the editor knowing them. -->
<template>
	<div class="nse-picker">
		<button v-if="!open" type="button" class="nse-picked" @click="open = true">
			<Icon :name="iconOf(modelValue.link_type)" />
			<span class="nse-picked-kind">{{ chosenKind }}</span>
			<span class="nse-picked-name">{{ modelValue.link_label }}</span>
			<span class="nse-picked-change">{{ __("Change", [], "Site editor") }}</span>
		</button>

		<template v-else>
			<label class="nse-search">
				<Icon name="search" />
				<input
					ref="search"
					v-model="text"
					type="search"
					:placeholder="__('Search a page, a product…')"
					@keydown.esc.stop="open = false" />
			</label>
			<div class="nse-choices" role="listbox">
				<template v-for="group in records" :key="group.kind">
					<p class="nse-group">{{ group.label }}</p>
					<button
						v-for="item in group.items"
						:key="item.value"
						type="button"
						role="option"
						class="nse-choice"
						:aria-selected="modelValue.link_type === group.kind && modelValue.link_value === item.value"
						@click="pick(group.kind, item.value, item.label)">
						<Icon :name="iconOf(group.kind)" />
						<span>{{ item.label }}</span>
					</button>
				</template>
				<p class="nse-group">{{ __("Also") }}</p>
				<button v-if="takesAddress" type="button" role="option" class="nse-choice" @click="address">
					<Icon name="globe" />
					<span>{{ __("External address") }}</span>
				</button>
				<button type="button" role="option" class="nse-choice" @click="pick('', null, '')">
					<Icon name="title" />
					<span>{{ __("No link (a heading)") }}</span>
				</button>
			</div>
		</template>

		<label v-if="!open && offered" class="nse-switch">
			<span>{{ offered }}</span>
			<input type="checkbox" role="switch" :checked="!!modelValue.with_branch" @change="held" />
		</label>

		<input
			v-if="!open && modelValue.link_type === 'url'"
			class="nse-input"
			type="text"
			:value="modelValue.link_url"
			:placeholder="'https://'"
			:aria-label="__('Address')"
			@input="typed" />
	</div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import type { Call } from "./api";
import Icon from "./Icon.vue";
import { iconOf } from "./kinds";
import { branchOffered, type Group } from "./model";
import { __ } from "./translate";

export type Link = {
	link_type: string;
	link_value: string | null;
	link_url: string | null;
	link_label: string;
	with_branch: number;
};

const props = defineProps<{ modelValue: Link; call: Call; site: string }>();
const emit = defineEmits<{ "update:modelValue": [Link] }>();

const open = ref(false);
const text = ref("");
const groups = ref<Group[]>([]);
const search = ref<HTMLInputElement>();
let waiting: number | undefined;

const records = computed(() => groups.value.filter((group) => group.items.length));
const offered = computed(() => branchOffered(groups.value, props.modelValue.link_type));
const takesAddress = computed(() => groups.value.some((group) => group.kind === "url"));
const chosenKind = computed(() => {
	const kind = props.modelValue.link_type;
	if (!kind) return __("No link (a heading)");
	return groups.value.find((group) => group.kind === kind)?.label ?? kind;
});

async function load() {
	groups.value = await props.call<Group[]>("builder.site_editor.menus.link_choices", {
		text: text.value,
		profile: props.site || null,
	});
}

// a record that holds others shows them unless switched off: the ERP's tree is what a shop's menu says
function pick(kind: string, value: string | null, label: string) {
	const with_branch = branchOffered(groups.value, kind) ? 1 : 0;
	emit("update:modelValue", {
		link_type: kind,
		link_value: value,
		link_url: null,
		link_label: label,
		with_branch,
	});
	open.value = false;
}

function address() {
	emit("update:modelValue", {
		link_type: "url",
		link_value: null,
		link_url: "",
		link_label: "",
		with_branch: 0,
	});
	open.value = false;
}

function held(event: Event) {
	const with_branch = (event.target as HTMLInputElement).checked ? 1 : 0;
	emit("update:modelValue", { ...props.modelValue, with_branch });
}

function typed(event: Event) {
	const value = (event.target as HTMLInputElement).value;
	emit("update:modelValue", { ...props.modelValue, link_url: value, link_label: value });
}

watch(text, () => {
	window.clearTimeout(waiting);
	waiting = window.setTimeout(load, 200);
});
watch(open, async (shown) => {
	if (!shown) return;
	await nextTick();
	search.value?.focus();
});
onMounted(load);
</script>
