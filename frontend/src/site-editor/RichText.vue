<!-- //// Neoffice — added file (no upstream equivalent): the text of an information page, with the few marks the server
//// keeps (builder/site_editor/rich_text.py): headings, bold, italic, lists and links. -->
<template>
	<div class="nse-rich" :data-readonly="!editable || undefined">
		<div v-if="editable && editor" class="nse-rich-bar" role="toolbar" :aria-label="__('Text formatting')">
			<button
				v-for="mark in marks"
				:key="mark.label"
				type="button"
				class="nse-iconbutton"
				:aria-label="mark.label"
				:title="mark.label"
				:aria-pressed="mark.active()"
				@mousedown.prevent
				@click="mark.run()">
				<Icon :name="mark.icon" />
			</button>
		</div>
		<form v-if="linking" class="nse-rich-link" @submit.prevent="setLink">
			<input
				v-model="href"
				class="nse-input"
				type="text"
				:placeholder="__('Address of the link')"
				autofocus />
			<button type="submit" class="nse-button">{{ __("Apply") }}</button>
		</form>
		<EditorContent :editor="editor" class="nse-rich-body" />
	</div>
</template>

<script setup lang="ts">
import StarterKit from "@tiptap/starter-kit";
import { EditorContent, useEditor } from "@tiptap/vue-3";
import { ref, watch } from "vue";
import Icon from "./Icon.vue";
import { __ } from "./translate";

const props = defineProps<{ modelValue: string; editable: boolean }>();
const emit = defineEmits<{ "update:modelValue": [html: string] }>();

const linking = ref(false);
const href = ref("");

const editor = useEditor({
	content: props.modelValue,
	editable: props.editable,
	// its styles are in the editor's own sheet: the document's head does not reach into the shadow root
	injectCSS: false,
	extensions: [
		StarterKit.configure({
			heading: { levels: [2, 3] },
			blockquote: false,
			code: false,
			codeBlock: false,
			horizontalRule: false,
			strike: false,
			link: { openOnClick: false, autolink: false },
		}),
	],
	onUpdate: ({ editor }) => emit("update:modelValue", editor.isEmpty ? "" : editor.getHTML()),
});

const chain = () => editor.value!.chain().focus();
const is = (name: string, attributes?: object) => editor.value?.isActive(name, attributes) ?? false;

const marks = [
	{
		icon: "heading" as const,
		label: __("Heading"),
		active: () => is("heading", { level: 2 }),
		run: () => chain().toggleHeading({ level: 2 }).run(),
	},
	{
		icon: "bold" as const,
		label: __("Bold"),
		active: () => is("bold"),
		run: () => chain().toggleBold().run(),
	},
	{
		icon: "italic" as const,
		label: __("Italic"),
		active: () => is("italic"),
		run: () => chain().toggleItalic().run(),
	},
	{
		icon: "list" as const,
		label: __("List"),
		active: () => is("bulletList"),
		run: () => chain().toggleBulletList().run(),
	},
	{
		icon: "link" as const,
		label: __("Link"),
		active: () => is("link"),
		run: () => {
			href.value = editor.value?.getAttributes("link").href ?? "";
			linking.value = !linking.value;
		},
	},
];

function setLink() {
	const address = href.value.trim();
	if (address) chain().extendMarkRange("link").setLink({ href: address }).run();
	else chain().extendMarkRange("link").unsetLink().run();
	linking.value = false;
}

watch(
	() => props.modelValue,
	(html) => {
		// only a change from outside (another source chosen, the page read again): typing already is there
		if (editor.value && html !== editor.value.getHTML() && !(html === "" && editor.value.isEmpty))
			editor.value.commands.setContent(html, { emitUpdate: false });
	},
);
watch(
	() => props.editable,
	(editable) => editor.value?.setEditable(editable),
);
</script>
