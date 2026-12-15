package com.chmaba.pos.data.store

import com.google.gson.Gson
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The body a corrected purchase-line cost is sent with.
 *
 * `PATCH /purchases/{id}/lines/cost` is keyed by product and variant, so the snake_case names are
 * part of the contract: a renamed key would be a 422 at the server and nothing to compile here.
 */
class PurchaseLineCostBodyTest {

    private val gson = Gson()

    @Test
    fun theCorrectionBodyUsesTheKeysTheEndpointReads() {
        val json = gson.toJson(
            PurchaseLineCostBody(
                productId = "ad179f5c-369a-41ff-9629-f43a1ed6c39f",
                variantId = "6f1d5c8e-2222-4333-8444-555566667777",
                unitCost = "1300.00",
            ),
        )
        assertEquals(
            """{"product_id":"ad179f5c-369a-41ff-9629-f43a1ed6c39f","variant_id":"6f1d5c8e-2222-4333-8444-555566667777","unit_cost":"1300.00"}""",
            json,
        )
    }

    @Test
    fun aProductLineOmitsTheVariantRatherThanSendingNull() {
        // The schema reads an absent variant as the product-level line; a literal null is not a
        // UUID and is not what the order snapshot stores for a plain product.
        val json = gson.toJson(PurchaseLineCostBody(productId = "p-1", unitCost = "2.50"))
        assertFalse(json.contains("variant_id"))
        assertTrue(json.contains("\"product_id\":\"p-1\""))
        assertTrue(json.contains("\"unit_cost\":\"2.50\""))
    }
}
