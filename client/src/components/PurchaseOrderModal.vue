<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="isOpen && backlogItem" class="modal-overlay" @click="close">
        <div class="modal-container" @click.stop>
          <div class="modal-header">
            <h3 class="modal-title">
              {{ mode === 'view' ? t('purchaseOrder.viewTitle') : t('purchaseOrder.createTitle') }}
            </h3>
            <button class="close-button" @click="close">
              <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
                <path d="M15 5L5 15M5 5L15 15" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
              </svg>
            </button>
          </div>

          <div class="modal-body">
            <!-- Backlog item summary (read-only, shown in both modes) -->
            <div class="item-summary">
              <div class="summary-field">
                <div class="info-label">{{ t('purchaseOrder.sku') }}</div>
                <div class="info-value mono">{{ backlogItem.item_sku }}</div>
              </div>
              <div class="summary-field wide">
                <div class="info-label">{{ t('purchaseOrder.itemName') }}</div>
                <div class="info-value">{{ translateProductName(backlogItem.item_name) }}</div>
              </div>
              <div class="summary-field">
                <div class="info-label">{{ t('purchaseOrder.orderId') }}</div>
                <div class="info-value mono">{{ backlogItem.order_id }}</div>
              </div>
              <div class="summary-field">
                <div class="info-label">{{ t('purchaseOrder.shortage') }}</div>
                <div class="info-value danger">{{ shortage }} {{ t('purchaseOrder.units') }}</div>
              </div>
            </div>

            <!-- Create mode: PO form -->
            <form v-if="mode === 'create'" class="po-form" novalidate @submit.prevent="submit">
              <div class="form-row">
                <div class="form-group full">
                  <label for="po-supplier">{{ t('purchaseOrder.supplierName') }}</label>
                  <input
                    id="po-supplier"
                    v-model="form.supplierName"
                    type="text"
                    class="form-input"
                    :placeholder="t('purchaseOrder.supplierPlaceholder')"
                    :disabled="submitting"
                  />
                </div>
              </div>

              <div class="form-row">
                <div class="form-group">
                  <label for="po-quantity">{{ t('purchaseOrder.quantity') }}</label>
                  <input
                    id="po-quantity"
                    v-model.number="form.quantity"
                    type="number"
                    min="1"
                    step="1"
                    class="form-input"
                    :class="{ invalid: form.quantity !== '' && !quantityValid }"
                    :disabled="submitting"
                  />
                  <span class="field-hint">{{ t('purchaseOrder.quantityHint') }}</span>
                </div>
                <div class="form-group">
                  <label for="po-unit-cost">{{ t('purchaseOrder.unitCost') }}</label>
                  <input
                    id="po-unit-cost"
                    v-model.number="form.unitCost"
                    type="number"
                    min="0"
                    step="0.01"
                    class="form-input"
                    :class="{ invalid: form.unitCost !== '' && !unitCostValid }"
                    :disabled="submitting"
                  />
                </div>
                <div class="form-group">
                  <label for="po-delivery">{{ t('purchaseOrder.expectedDelivery') }}</label>
                  <input
                    id="po-delivery"
                    v-model="form.expectedDeliveryDate"
                    type="date"
                    class="form-input"
                    :disabled="submitting"
                  />
                </div>
              </div>

              <div class="form-row">
                <div class="form-group full">
                  <label for="po-notes">
                    {{ t('purchaseOrder.notes') }}
                    <span class="optional">({{ t('purchaseOrder.optional') }})</span>
                  </label>
                  <textarea
                    id="po-notes"
                    v-model="form.notes"
                    rows="3"
                    class="form-input form-textarea"
                    :placeholder="t('purchaseOrder.notesPlaceholder')"
                    :disabled="submitting"
                  ></textarea>
                </div>
              </div>

              <div class="total-row">
                <span class="total-label">{{ t('purchaseOrder.total') }}</span>
                <span class="total-value">{{ formattedFormTotal }}</span>
              </div>

              <div v-if="submitError" class="error-message" role="alert">{{ submitError }}</div>
            </form>

            <!-- View mode: existing PO, read-only -->
            <template v-else>
              <div v-if="loading" class="state-message">{{ t('purchaseOrder.loading') }}</div>
              <div v-else-if="loadError" class="error-message" role="alert">{{ loadError }}</div>
              <div v-else-if="purchaseOrder" class="info-grid">
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.poNumber') }}</div>
                  <div class="info-value mono">{{ purchaseOrder.id }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.status') }}</div>
                  <div class="info-value">
                    <span class="status-badge" :class="statusClass(purchaseOrder.status)">
                      {{ translateStatus(purchaseOrder.status) }}
                    </span>
                  </div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.supplier') }}</div>
                  <div class="info-value">{{ purchaseOrder.supplier_name }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.quantity') }}</div>
                  <div class="info-value">{{ purchaseOrder.quantity }} {{ t('purchaseOrder.units') }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.unitCost') }}</div>
                  <div class="info-value">{{ formatUsd(purchaseOrder.unit_cost) }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.total') }}</div>
                  <div class="info-value strong">{{ formatUsd(purchaseOrder.quantity * purchaseOrder.unit_cost) }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.expectedDelivery') }}</div>
                  <div class="info-value">{{ formatDateOnly(purchaseOrder.expected_delivery_date) }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.createdDate') }}</div>
                  <div class="info-value">{{ formatDateTime(purchaseOrder.created_date) }}</div>
                </div>
                <div class="info-item full">
                  <div class="info-label">{{ t('purchaseOrder.notes') }}</div>
                  <div class="info-value notes">{{ purchaseOrder.notes || t('purchaseOrder.noNotes') }}</div>
                </div>
              </div>
            </template>
          </div>

          <div class="modal-footer">
            <template v-if="mode === 'create'">
              <button class="btn-secondary" :disabled="submitting" @click="close">{{ t('common.cancel') }}</button>
              <button class="btn-primary" :disabled="!formValid || submitting" @click="submit">
                {{ submitting ? t('purchaseOrder.submitting') : t('purchaseOrder.submit') }}
              </button>
            </template>
            <button v-else class="btn-secondary" @click="close">{{ t('common.close') }}</button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script>
import { ref, computed, watch } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'

export default {
  name: 'PurchaseOrderModal',
  props: {
    isOpen: {
      type: Boolean,
      default: false
    },
    backlogItem: {
      type: Object,
      default: null
    },
    mode: {
      type: String,
      default: 'create',
      validator: (value) => ['create', 'view'].includes(value)
    }
  },
  emits: ['close', 'po-created'],
  setup(props, { emit }) {
    const { t, currentLocale, translateProductName } = useI18n()

    const emptyForm = () => ({
      supplierName: '',
      quantity: '',
      unitCost: '',
      expectedDeliveryDate: '',
      notes: ''
    })

    const form = ref(emptyForm())
    const submitting = ref(false)
    const submitError = ref(null)

    const purchaseOrder = ref(null)
    const loading = ref(false)
    const loadError = ref(null)

    // Incremented on every open so a slow GET from a previous open cannot
    // overwrite the PO shown for the item that is open now.
    let requestId = 0

    const shortage = computed(() => {
      if (!props.backlogItem) return 0
      return props.backlogItem.quantity_needed - props.backlogItem.quantity_available
    })

    // v-model.number yields '' for an empty input and a number otherwise,
    // so a type check is needed before the range check.
    const quantityValid = computed(() => {
      const q = form.value.quantity
      return typeof q === 'number' && Number.isInteger(q) && q > 0
    })

    const unitCostValid = computed(() => {
      const c = form.value.unitCost
      return typeof c === 'number' && Number.isFinite(c) && c >= 0
    })

    const formValid = computed(() => {
      return form.value.supplierName.trim() !== '' &&
        quantityValid.value &&
        unitCostValid.value &&
        /^\d{4}-\d{2}-\d{2}$/.test(form.value.expectedDeliveryDate)
    })

    // Unit cost is entered in USD (the API stores USD), so the total is always
    // shown in USD rather than converted with the locale currency; converting
    // would show a total in a different currency from the number just typed.
    const formatUsd = (amount) => {
      if (typeof amount !== 'number' || !Number.isFinite(amount)) return '-'
      return amount.toLocaleString('en-US', { style: 'currency', currency: 'USD' })
    }

    const formattedFormTotal = computed(() => {
      if (!quantityValid.value || !unitCostValid.value) return '-'
      return formatUsd(form.value.quantity * form.value.unitCost)
    })

    const resetForm = () => {
      form.value = emptyForm()
      // Default the quantity to the shortage; fall back to 1 if the item has
      // no positive shortage so the default is still a valid quantity.
      form.value.quantity = shortage.value > 0 ? shortage.value : 1
      submitting.value = false
      submitError.value = null
    }

    const loadPurchaseOrder = async () => {
      const thisRequest = ++requestId
      purchaseOrder.value = null
      loadError.value = null
      loading.value = true
      try {
        const po = await api.getPurchaseOrderByBacklogItem(props.backlogItem.id)
        if (thisRequest === requestId) purchaseOrder.value = po
      } catch (err) {
        if (thisRequest === requestId) {
          loadError.value = extractErrorMessage(err, t('purchaseOrder.loadFailed'))
        }
        console.error('Failed to load purchase order:', err)
      } finally {
        if (thisRequest === requestId) loading.value = false
      }
    }

    // FastAPI returns { detail: "message" } for raised HTTPExceptions, but
    // { detail: [{ msg, ... }] } for request validation errors (422).
    const extractErrorMessage = (err, fallback) => {
      const detail = err?.response?.data?.detail
      if (typeof detail === 'string' && detail) return detail
      if (Array.isArray(detail) && detail.length) {
        return detail.map(d => d.msg || String(d)).join('; ')
      }
      return fallback
    }

    // Reset state every time the modal opens, and also if the parent swaps the
    // backlog item or mode while it is already open. Watching the item by
    // reference means in-place edits to it (e.g. Dashboard setting
    // purchase_order_id after a create) do not trigger a reset.
    watch(() => [props.isOpen, props.backlogItem, props.mode], ([open]) => {
      if (!open || !props.backlogItem) return
      resetForm()
      purchaseOrder.value = null
      loadError.value = null
      if (props.mode === 'view') {
        loadPurchaseOrder()
      } else {
        // Invalidate any in-flight view request from a previous open.
        requestId++
        loading.value = false
      }
    }, { immediate: true })

    const submit = async () => {
      if (!formValid.value || submitting.value) return
      submitting.value = true
      submitError.value = null
      try {
        const notes = form.value.notes.trim()
        const created = await api.createPurchaseOrder({
          backlog_item_id: props.backlogItem.id,
          supplier_name: form.value.supplierName.trim(),
          quantity: form.value.quantity,
          unit_cost: form.value.unitCost,
          expected_delivery_date: form.value.expectedDeliveryDate,
          ...(notes ? { notes } : {})
        })
        emit('po-created', created)
      } catch (err) {
        // Keep the modal open with the user's input so they can correct it.
        submitError.value = extractErrorMessage(err, t('purchaseOrder.createFailed'))
        console.error('Failed to create purchase order:', err)
      } finally {
        submitting.value = false
      }
    }

    const close = () => {
      if (submitting.value) return
      emit('close')
    }

    const dateLocale = computed(() => (currentLocale.value === 'ja' ? 'ja-JP' : 'en-US'))

    // Parse "YYYY-MM-DD" as a local calendar date. new Date('YYYY-MM-DD') is
    // treated as UTC midnight and shows the previous day west of UTC.
    const formatDateOnly = (dateString) => {
      if (!dateString) return 'N/A'
      const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateString)
      const date = match
        ? new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
        : new Date(dateString)
      if (isNaN(date.getTime())) return dateString
      return date.toLocaleDateString(dateLocale.value, { year: 'numeric', month: 'long', day: 'numeric' })
    }

    const formatDateTime = (dateString) => {
      if (!dateString) return 'N/A'
      const date = new Date(dateString)
      if (isNaN(date.getTime())) return dateString
      return date.toLocaleString(dateLocale.value, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      })
    }

    const translateStatus = (status) => {
      if (!status) return '-'
      const key = `purchaseOrder.statuses.${status.toLowerCase()}`
      const translated = t(key)
      // t() returns the key itself when no translation exists.
      return translated === key ? status : translated
    }

    const statusClass = (status) => (status ? status.toLowerCase() : '')

    return {
      t,
      translateProductName,
      form,
      submitting,
      submitError,
      purchaseOrder,
      loading,
      loadError,
      shortage,
      quantityValid,
      unitCostValid,
      formValid,
      formattedFormTotal,
      formatUsd,
      formatDateOnly,
      formatDateTime,
      translateStatus,
      statusClass,
      submit,
      close
    }
  }
}
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2000;
  padding: 1rem;
}

.modal-container {
  background: white;
  border-radius: 12px;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.15);
  max-width: 700px;
  width: 100%;
  max-height: 90vh;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1.5rem;
  border-bottom: 1px solid #e2e8f0;
}

.modal-title {
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.025em;
}

.close-button {
  background: none;
  border: none;
  color: #64748b;
  cursor: pointer;
  padding: 0.5rem;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  transition: all 0.15s ease;
}

.close-button:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 1.5rem 2rem 2rem;
}

/* Backlog item summary */
.item-summary {
  display: grid;
  grid-template-columns: 1fr 2fr 1fr 1fr;
  gap: 1rem;
  padding: 1rem 1.25rem;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  margin-bottom: 1.5rem;
}

.summary-field {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
  min-width: 0;
}

.info-label {
  font-size: 0.75rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
}

.info-value {
  font-size: 0.938rem;
  color: #0f172a;
  font-weight: 500;
  overflow-wrap: anywhere;
}

.info-value.mono {
  font-family: 'Monaco', 'Courier New', monospace;
  color: #2563eb;
}

.info-value.danger {
  color: #dc2626;
  font-weight: 600;
}

.info-value.strong {
  font-weight: 700;
}

.info-value.notes {
  white-space: pre-wrap;
  color: #334155;
}

/* Create form */
.po-form {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.form-row {
  display: flex;
  gap: 1rem;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
  flex: 1;
  min-width: 0;
}

.form-group label {
  font-size: 0.875rem;
  font-weight: 600;
  color: #475569;
}

.optional {
  font-weight: 400;
  color: #94a3b8;
}

.form-input {
  padding: 0.625rem 0.75rem;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  font-size: 0.938rem;
  color: #0f172a;
  background: white;
  font-family: inherit;
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
  width: 100%;
}

.form-input:focus {
  outline: none;
  border-color: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.1);
}

.form-input.invalid {
  border-color: #ef4444;
}

.form-input:disabled {
  background: #f1f5f9;
  color: #64748b;
}

.form-textarea {
  resize: vertical;
  min-height: 72px;
}

.field-hint {
  font-size: 0.75rem;
  color: #94a3b8;
}

.total-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.875rem 1.25rem;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
}

.total-label {
  font-size: 0.813rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
}

.total-value {
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
}

.error-message {
  padding: 0.75rem 1rem;
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 8px;
  color: #991b1b;
  font-size: 0.875rem;
  font-weight: 500;
}

.state-message {
  padding: 2rem;
  text-align: center;
  color: #64748b;
  font-size: 0.938rem;
}

/* View mode */
.info-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 1.25rem 1.5rem;
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
}

.info-item.full {
  grid-column: 1 / -1;
}

.status-badge {
  display: inline-block;
  padding: 0.25rem 0.75rem;
  border-radius: 6px;
  font-size: 0.813rem;
  font-weight: 600;
  background: #f1f5f9;
  color: #334155;
}

.status-badge.pending {
  background: #fef3c7;
  color: #92400e;
}

.status-badge.ordered,
.status-badge.shipped {
  background: #dbeafe;
  color: #1e40af;
}

.status-badge.received,
.status-badge.delivered {
  background: #d1fae5;
  color: #065f46;
}

.status-badge.cancelled {
  background: #fee2e2;
  color: #991b1b;
}

.modal-footer {
  padding: 1.25rem 1.5rem;
  border-top: 1px solid #e2e8f0;
  display: flex;
  justify-content: flex-end;
  gap: 0.75rem;
}

.btn-secondary,
.btn-primary {
  padding: 0.625rem 1.25rem;
  border-radius: 8px;
  font-weight: 500;
  font-size: 0.875rem;
  cursor: pointer;
  transition: all 0.15s ease;
  font-family: inherit;
}

.btn-secondary {
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  color: #334155;
}

.btn-secondary:hover:not(:disabled) {
  background: #e2e8f0;
  border-color: #cbd5e1;
}

.btn-primary {
  background: #2563eb;
  border: 1px solid #2563eb;
  color: white;
  font-weight: 600;
}

.btn-primary:hover:not(:disabled) {
  background: #1d4ed8;
  border-color: #1d4ed8;
}

.btn-primary:disabled,
.btn-secondary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Stack the summary and form fields in narrow windows */
@media (max-width: 640px) {
  .item-summary {
    grid-template-columns: 1fr 1fr;
  }

  .form-row {
    flex-direction: column;
  }
}

/* Modal transition animations */
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.2s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-active .modal-container,
.modal-leave-active .modal-container {
  transition: transform 0.2s ease;
}

.modal-enter-from .modal-container,
.modal-leave-to .modal-container {
  transform: scale(0.95);
}
</style>
