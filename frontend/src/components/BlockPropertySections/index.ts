import accessibilitySection from "@/components/BlockPropertySections/AccessibilitySection";
import collectionOptionsSection from "@/components/BlockPropertySections/CollectionOptionsSection";
import customAttributesSection from "@/components/BlockPropertySections/CustomAttributesSection";
import dataKeySection from "@/components/BlockPropertySections/DataKeySection";
import dimensionSection from "@/components/BlockPropertySections/DimensionSection";
import editorConfigSection from "@/components/BlockPropertySections/EditorConfigSection";
import HTMLOptionsSection from "@/components/BlockPropertySections/HTMLOptionsSection";
import imageOptionsSection from "@/components/BlockPropertySections/ImageOptionsSection";
import inputOptionsSection from "@/components/BlockPropertySections/InputOptionsSection";
import layoutSection from "@/components/BlockPropertySections/LayoutSection";
import linkSection from "@/components/BlockPropertySections/LinkSection";
import moreStylesSection from "@/components/BlockPropertySections/MoreStylesSection";
import optionsSection from "@/components/BlockPropertySections/OptionsSection";
import positionSection from "@/components/BlockPropertySections/PositionSection";
//// Neoffice — see the first entry of `sections` below.
import siteComponentSection from "@/components/BlockPropertySections/SiteComponentSection";
import spacingSection from "@/components/BlockPropertySections/SpacingSection";
import standardPropsInputSection from "@/components/BlockPropertySections/StandardPropsInputSection";
import styleSection from "@/components/BlockPropertySections/StyleSection";
import transitionSection from "@/components/BlockPropertySections/TransitionSection";
import typographySection from "@/components/BlockPropertySections/TypographySection";
import videoOptionsSection from "@/components/BlockPropertySections/VideoOptionsSection";
import { createRegistry, type RegistryItem } from "@/utils/createRegistry";
//// Neoffice — see the first entry of `sections` below.
import { editorExtensionOn } from "@/utils/neofficeBoot";
import type { Component, ComputedRef } from "vue";

export type BlockProperty = {
	component: Component;
	getProps?: () => Record<string, unknown>;
	events?: Record<string, unknown>;
	searchKeyWords: string;
	condition?: () => boolean;
	innerText?: string;
	usedStyleProperties?: string[];
};

export type PropertySection = RegistryItem & {
	properties: BlockProperty[] | (() => BlockProperty[]);
	collapsed?: boolean | ComputedRef<boolean>;
};

export const propertySections = createRegistry<PropertySection>();

const sections = [
	//// Neoffice — first, so a block that carries a component's tag shows the way to its options before its raw HTML.
	//// Under the key builder_neoffice_plugin our editor extension registers it, first too (builder/neoffice_editor).
	...(editorExtensionOn() ? [] : [siteComponentSection]),
	standardPropsInputSection,
	collectionOptionsSection,
	linkSection,
	imageOptionsSection,
	HTMLOptionsSection,
	videoOptionsSection,
	inputOptionsSection,
	positionSection,
	typographySection,
	styleSection,
	dimensionSection,
	layoutSection,
	spacingSection,
	transitionSection,
	optionsSection,
	dataKeySection,
	accessibilitySection,
	customAttributesSection,
	editorConfigSection,
	moreStylesSection,
] as PropertySection[];

// registered at module load: stylePropertiesWithControls reads the registry
// before the property panel mounts
sections.forEach(propertySections.register);
