export const PRODUCT_COLORS = ["#d7c0a2", "#b9d7a2", "#f0c986", "#f2c1a3", "#b79a83", "#c99e83", "#e9aab6", "#b3b6d9", "#d6a16f", "#a9c7bf"];

/** Map an API product (with balances/variants) to the register's product shape. */
export function mapApiProduct(product, index = 0) {
  const variantStock = Array.isArray(product.variants) && product.variants.length
    ? product.variants.reduce((sum, variant) => sum + (Number(variant.on_hand) || 0), 0)
    : null;
  const stock = variantStock != null ? variantStock : (product.on_hand ?? 0);
  return {
    ...product,
    id: product.id,
    name: product.name,
    category: product.category?.name || "Uncategorized",
    price: Number(product.price),
    stock,
    sku: product.sku,
    status: stock < (product.reorder_point ?? 10) ? "Low stock" : "In stock",
    image: product.image || null,
    color: PRODUCT_COLORS[index % PRODUCT_COLORS.length],
    letter: product.name.slice(0, 2).toUpperCase(),
    categoryId: product.category_id,
  };
}
