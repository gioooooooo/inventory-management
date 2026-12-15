<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card budget-card">
        <div class="budget-row">
          <label for="restock-budget" class="budget-label">{{ t('restocking.budget') }}</label>
          <input
            id="restock-budget"
            v-model.number="budget"
            type="range"
            class="budget-slider"
            :min="0"
            :max="maxBudget"
            :step="BUDGET_STEP"
          />
          <span class="budget-value">{{ formatCurrency(budget, currentCurrency) }}</span>
        </div>
        <p class="budget-hint">{{ t('restocking.budgetHint') }}</p>
        <p class="budget-hint">{{ t('restocking.filterNote') }}</p>
      </div>

      <div class="stats-grid">
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.totalCost') }}</div>
          <div class="stat-value">{{ formatCurrencyWithDecimals(orderTotal, currentCurrency, 2) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.remaining') }}</div>
          <div class="stat-value">{{ formatCurrencyWithDecimals(remainingBudget, currentCurrency, 2) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.itemsSelected') }}</div>
          <div class="stat-value">{{ includedRows.length }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('restocking.leadTime') }}</div>
          <div class="stat-value">
            {{ orderLeadTime > 0 ? t('restocking.leadTimeDays', { count: orderLeadTime }) : '-' }}
          </div>
        </div>
      </div>

      <div v-if="successOrder" class="success-message">
        {{ t('restocking.orderPlaced', { orderNumber: successOrder.orderNumber, days: successOrder.days }) }}
        <router-link to="/orders" class="success-link">{{ t('restocking.viewOrders') }}</router-link>
      </div>
      <div v-if="orderError" class="error">{{ orderError }}</div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendations') }} ({{ includedRows.length }})</h3>
          <button
            type="button"
            class="place-order-btn"
            :disabled="includedRows.length === 0 || submitting"
            @click="placeOrder"
          >
            {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
          </button>
        </div>

        <p v-if="includedRows.length === 0" class="empty-note">{{ t('restocking.noRecommendations') }}</p>

        <div class="table-container">
          <table class="restock-table">
            <thead>
              <tr>
                <th class="col-include">{{ t('restocking.table.include') }}</th>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.itemName') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th class="col-num">{{ t('restocking.table.quantity') }}</th>
                <th class="col-num">{{ t('restocking.table.unitCost') }}</th>
                <th class="col-num">{{ t('restocking.table.lineTotal') }}</th>
                <th class="col-num">{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in recommendations"
                :key="row.item_sku"
                :class="{ 'not-included': !row.included }"
              >
                <td class="col-include">
                  <input
                    type="checkbox"
                    :checked="row.ticked"
                    :aria-label="t('restocking.table.include') + ' ' + row.item_sku"
                    @change="toggleSku(row.item_sku)"
                  />
                </td>
                <td><strong>{{ row.item_sku }}</strong></td>
                <td>{{ translateProductName(row.item_name) }}</td>
                <td>
                  <span :class="['badge', row.trend]">{{ t(`trends.${row.trend}`) }}</span>
                </td>
                <td class="col-num">
                  <template v-if="row.included">
                    {{ row.quantity.toLocaleString() }}
                    <span v-if="row.partial" class="partial-tag">{{ t('restocking.partial') }}</span>
                  </template>
                  <template v-else>-</template>
                </td>
                <td class="col-num">{{ formatCurrencyWithDecimals(row.unit_cost, currentCurrency, 2) }}</td>
                <td class="col-num">
                  {{ row.included ? formatCurrencyWithDecimals(row.lineTotal, currentCurrency, 2) : '-' }}
                </td>
                <td class="col-num">{{ t('restocking.leadTimeDays', { count: row.lead_time_days }) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, watch, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency, formatCurrencyWithDecimals } from '../utils/currency'

const BUDGET_STEP = 500
const DEFAULT_BUDGET = 25000

// Lower rank sorts first: items with rising demand are restocked before stable or falling ones.
const TREND_RANK = { increasing: 0, stable: 1, decreasing: 2 }

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency, translateProductName } = useI18n()

    const loading = ref(true)
    const error = ref(null)
    const forecasts = ref([])

    // Budget is always held in USD; only the display converts to the active currency.
    const budget = ref(0)
    // SKUs the user has unticked. Replaced (not mutated) on toggle so watchers fire.
    const excludedSkus = ref([])

    const submitting = ref(false)
    const successOrder = ref(null)
    const orderError = ref(null)

    // Slider ceiling: the cost of buying every forecast at full forecasted demand,
    // rounded up to the next slider step so the whole catalogue is reachable.
    const maxBudget = computed(() => {
      const fullCost = forecasts.value.reduce(
        (sum, f) => sum + f.forecasted_demand * f.unit_cost,
        0
      )
      return Math.ceil(fullCost / BUDGET_STEP) * BUDGET_STEP
    })

    // Core recommendation logic. Recomputed locally on every slider move or tick change;
    // no API call is made until the order is placed.
    const recommendations = computed(() => {
      // 1. Rank: trend first (increasing, stable, decreasing), then larger demand growth
      //    first, then SKU so ties always resolve in the same order.
      const ranked = [...forecasts.value].sort((a, b) => {
        const trendDiff = (TREND_RANK[a.trend] ?? 3) - (TREND_RANK[b.trend] ?? 3)
        if (trendDiff !== 0) return trendDiff
        const growthA = a.forecasted_demand - a.current_demand
        const growthB = b.forecasted_demand - b.current_demand
        if (growthA !== growthB) return growthB - growthA
        return a.item_sku.localeCompare(b.item_sku)
      })

      // 2. Walk the ranked list spending the budget. All money math is in integer cents
      //    so float drift can never push the order total above the budget.
      let remainingCents = Math.round(budget.value * 100)
      // Set once the first ticked item no longer fits; every later item is left out
      // so the order stays strictly in priority order.
      let budgetExhausted = false

      return ranked.map(f => {
        const ticked = !excludedSkus.value.includes(f.item_sku)
        const unitCents = Math.round(f.unit_cost * 100)
        let quantity = 0
        let partial = false

        if (ticked && !budgetExhausted) {
          const fullQuantity = f.forecasted_demand
          const fullCents = fullQuantity * unitCents
          if (fullCents <= remainingCents) {
            quantity = fullQuantity
          } else {
            // First ticked item that does not fit: buy as many whole units as the
            // remaining budget allows, then stop recommending anything further.
            budgetExhausted = true
            const affordable = unitCents > 0 ? Math.floor(remainingCents / unitCents) : 0
            if (affordable >= 1) {
              quantity = affordable
              partial = true
            }
          }
          remainingCents -= quantity * unitCents
        }

        // 3. Row = forecast fields plus the computed order line.
        return {
          ...f,
          quantity,
          lineTotal: (quantity * unitCents) / 100,
          included: quantity > 0,
          partial,
          ticked
        }
      })
    })

    const includedRows = computed(() => recommendations.value.filter(r => r.included))

    // Sum in cents for the same reason as above, then convert back to dollars.
    const orderTotal = computed(() => {
      const cents = includedRows.value.reduce((sum, r) => sum + Math.round(r.lineTotal * 100), 0)
      return cents / 100
    })

    const remainingBudget = computed(() => {
      return (Math.round(budget.value * 100) - Math.round(orderTotal.value * 100)) / 100
    })

    // The order arrives when its slowest line arrives.
    const orderLeadTime = computed(() => {
      return includedRows.value.reduce((max, r) => Math.max(max, r.lead_time_days || 0), 0)
    })

    const toggleSku = (sku) => {
      if (excludedSkus.value.includes(sku)) {
        excludedSkus.value = excludedSkus.value.filter(s => s !== sku)
      } else {
        excludedSkus.value = [...excludedSkus.value, sku]
      }
    }

    // A success message describes a specific order; hide it once the user starts
    // shaping a new one.
    watch([budget, excludedSkus], () => {
      successOrder.value = null
    })

    const loadForecasts = async () => {
      try {
        loading.value = true
        error.value = null
        forecasts.value = await api.getDemandForecasts()
        budget.value = Math.min(DEFAULT_BUDGET, maxBudget.value)
      } catch (err) {
        error.value = t('restocking.loadFailed')
        console.error('Failed to load demand forecasts:', err)
      } finally {
        loading.value = false
      }
    }

    const placeOrder = async () => {
      if (includedRows.value.length === 0 || submitting.value) return
      submitting.value = true
      orderError.value = null
      successOrder.value = null
      try {
        const order = await api.createRestockOrder({
          budget: budget.value,
          items: includedRows.value.map(r => ({ item_sku: r.item_sku, quantity: r.quantity }))
        })
        successOrder.value = {
          orderNumber: order.order_number,
          days: order.lead_time_days
        }
      } catch (err) {
        const detail = err.response?.data?.detail
        orderError.value = detail ? `${t('restocking.orderFailed')}: ${detail}` : t('restocking.orderFailed')
        console.error('Failed to place restock order:', err)
      } finally {
        submitting.value = false
      }
    }

    onMounted(loadForecasts)

    return {
      t,
      currentCurrency,
      translateProductName,
      formatCurrency,
      formatCurrencyWithDecimals,
      BUDGET_STEP,
      loading,
      error,
      budget,
      maxBudget,
      recommendations,
      includedRows,
      orderTotal,
      remainingBudget,
      orderLeadTime,
      toggleSku,
      submitting,
      successOrder,
      orderError,
      placeOrder
    }
  }
}
</script>

<style scoped>
.budget-row {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.budget-label {
  font-weight: 600;
  color: #0f172a;
  white-space: nowrap;
}

.budget-slider {
  flex: 1;
  accent-color: #3b82f6;
  cursor: pointer;
}

.budget-value {
  min-width: 120px;
  text-align: right;
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
}

.budget-hint {
  margin-top: 0.5rem;
  font-size: 0.813rem;
  color: #64748b;
}

.place-order-btn {
  background: #3b82f6;
  color: white;
  border: none;
  border-radius: 6px;
  padding: 0.5rem 1rem;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.place-order-btn:hover:not(:disabled) {
  background: #2563eb;
}

.place-order-btn:disabled {
  background: #94a3b8;
  cursor: not-allowed;
}

.success-message {
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  color: #065f46;
  padding: 1rem;
  border-radius: 8px;
  margin: 1rem 0;
  font-size: 0.938rem;
}

.success-link {
  margin-left: 0.5rem;
  color: #2563eb;
  font-weight: 600;
}

.empty-note {
  color: #64748b;
  font-size: 0.875rem;
  margin-bottom: 0.75rem;
}

.col-include {
  width: 80px;
  text-align: center;
}

.col-num {
  text-align: right;
  white-space: nowrap;
}

.restock-table tr.not-included td {
  opacity: 0.5;
}

/* Keep the checkbox fully visible so excluded rows can be re-ticked easily. */
.restock-table tr.not-included td.col-include {
  opacity: 1;
}

.partial-tag {
  display: inline-block;
  margin-left: 0.375rem;
  padding: 0.063rem 0.375rem;
  border-radius: 4px;
  background: #fed7aa;
  color: #92400e;
  font-size: 0.688rem;
  font-weight: 600;
  text-transform: uppercase;
}
</style>
