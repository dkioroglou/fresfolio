const { defineComponent } = Vue;

const ProcessesDrawer = defineComponent({
    name: 'ProcessesDrawer',
    props: {
        modelValue: { type: Boolean, default: false },
        width: { type: Number, default: 300 },
        processes: { type: Array, default: () => [] }
    },
    emits: ['update:modelValue', 'refresh'],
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
                    <q-btn 
                        class='q-ml-sm'
                        round
                        color="primary" 
                        size='sm' 
                        @click="$emit('refresh')" 
                        icon="sync"
                    />
                    <h3 class="q-ml-md q-ma-none">Processes running</h3>
                </div>
            </div>

            <div v-if="processes.length !== 0" class="bg-transparent">
                <q-list separator class="app-process-list">
                    <q-item v-for="(item, itemIDX) in processes" :key="itemIDX">
                        <q-item-section avatar>
                            <q-spinner-dots color="primary" size="1.4em" />
                        </q-item-section>
                        <q-item-section>
                            <q-item-label class="app-main-text-color">
                                {{item}}
                            </q-item-label>
                        </q-item-section>
                    </q-item>
                </q-list>
            </div>
            <div v-else class="app-main-text-color">
                No process is currently running
            </div>

        </div>
    </q-drawer>
    `
});

export default ProcessesDrawer;
