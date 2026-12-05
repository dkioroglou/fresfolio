const { defineComponent } = Vue;

import SectionCard from '/static/js/vue_assets/components/section_card.js'

const PinnedDrawer = defineComponent({
    name: 'PinnedDrawer',
    components: {
        SectionCard
    },
    props: {
        modelValue: { type: Boolean, default: false },
        width: { type: Number, default: 300 },
        sections: { type: Array, default: () => [] },
        expandAll: { type: Boolean, default: false }
    },
    emits: [
        'update:modelValue',
        'clear',
        'delete-section',
        'pin-section',
        'get-view',
        'open-with-ace-editor',
        'start-process'
    ],
    methods: {
        close() {
            this.$emit('update:modelValue', false);
        }
    },
    template: `
    <q-drawer 
        overlay
        :model-value="modelValue"
        @update:model-value="$emit('update:modelValue', $event)"
        side='right' 
        class="app-page-container-color" 
        :width="width"
    >
        <div class="col q-px-xl">

            <div class="q-mt-md q-mb-md row items-center justify-between">
                <div class="row items-center">
                    <q-btn 
                        round
                        color="primary" 
                        size='sm' 
                        @click="close" 
                        icon="close"
                    />
                    <h3 class="q-ml-md q-ma-none">Pinned sections</h3>
                </div>
                <q-btn 
                    color="primary" 
                    size='sm' 
                    @click="$emit('clear')" 
                    label="Clear"
                />
            </div>

            <template v-if="sections.length">
                <section-card 
                    v-for="(sectionJSON, index) in sections" :key="sectionJSON.projectID + '-' + sectionJSON.ID" 
                    :section-data="sections[index]" 
                    :expand-section="expandAll"
                    @delete-section="(...args) => $emit('delete-section', ...args)"
                    @pin-section="(...args) => $emit('pin-section', ...args)"
                    @get-view="(...args) => $emit('get-view', ...args)"
                    @open-with-ace-editor="(...args) => $emit('open-with-ace-editor', ...args)"
                    @start-process="(...args) => $emit('start-process', ...args)"
                />
            </template>

        </div>
    </q-drawer>
    `
});

export default PinnedDrawer;
