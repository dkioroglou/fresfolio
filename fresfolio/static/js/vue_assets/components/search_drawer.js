const { defineComponent } = Vue;

import SectionCard from '/static/js/vue_assets/components/section_card.js'

const SearchDrawer = defineComponent({
    name: 'SearchDrawer',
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
    data () {
        return {
            showSearchSectionsDialog: false,
            searchSectionsOrder: ""
        }
    },
    methods: {
        close() {
            this.$emit('update:modelValue', false);
        },
        getSearchSectionsOrder() {
            this.searchSectionsOrder = "";
            this.sections.forEach(section => {
                this.searchSectionsOrder += section['ID'] + "-" + section['title'] + "\n"
            })
            this.showSearchSectionsDialog = true;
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
                    <h3 class="q-ml-md q-ma-none">Search results</h3>
                </div>
                <div>
                    <q-btn 
                        color="primary" 
                        class="q-mr-md"
                        size='sm' 
                        @click="getSearchSectionsOrder()" 
                        label="Sections"
                    />
                    <q-btn 
                        color="primary" 
                        size='sm' 
                        @click="$emit('clear')" 
                        label="Clear"
                    />
                </div>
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

            <!--VIEW SEARCH SECTIONS DIALOG START-->
            <q-dialog v-model="showSearchSectionsDialog">
                <q-card class="app-bg-color-5" style="min-width: 700px; max-width: 90vw;">
                    <q-card-section>
                        <div class="text-h6">Search sections</div>
                    </q-card-section>

                    <q-card-section>
                        <q-input
                            v-model="searchSectionsOrder"
                            type="textarea"
                            autogrow
                            outlined
                        />
                    </q-card-section>

                    <q-card-actions align="right">
                        <q-btn flat color="secondary" label="Cancel" v-close-popup />
                    </q-card-actions>
                </q-card>
            </q-dialog>
            <!--VIEW SEARCH SECTIONS DIALOG END-->

        </div>
    </q-drawer>
    `
});

export default SearchDrawer;
