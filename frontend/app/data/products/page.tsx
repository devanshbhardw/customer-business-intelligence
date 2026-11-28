"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useState } from "react";
import { DataTable, NotesLine } from "@/components/DataTable";
import { PRODUCT_COLUMNS, ProductModal } from "@/components/ProductViews";
import { Card, PageHeader, Select, SyntheticBadge } from "@/components/ui";
import { useApi } from "@/lib/api";
import { label } from "@/lib/format";

function ProductsInner() {
  const initialCategory = useSearchParams().get("category") ?? "";
  const [category, setCategory] = useState(initialCategory);
  const [stock, setStock] = useState("all");
  const [view, setView] = useState<string | null>(null);
  const [notes, setNotes] = useState<string[]>([]);
  const onNotes = useCallback((n: string[]) => setNotes(n), []);
  const cats = useApi<any>("/data/categories");
  return (
    <>
      <PageHeader title="Products" subtitle="Every product with SKU, quantity sold, salable and overall quantity, and price. Click View for the full product details.">
        <SyntheticBadge />
      </PageHeader>
      <Card>
        <DataTable endpoint="/data/products" defaultSort="units_sold" searchPlaceholder="Search SKU, product name or ID…" onNotes={onNotes}
          params={{ category: category || undefined, stock }}
          toolbar={<>
            <Select label="Category" value={category} onChange={setCategory}
                    options={[{ value: "", label: "All categories" }, ...(cats.data?.rows ?? []).map((c: any) => ({ value: c.category, label: label(c.category) }))]} />
            <Select label="Stock" value={stock} onChange={setStock}
                    options={[{ value: "all", label: "All" }, { value: "in_stock", label: "In stock" }, { value: "out_of_stock", label: "Out of stock" }]} />
          </>}
          columns={PRODUCT_COLUMNS((r) => setView(r.product_id))} />
        <NotesLine notes={notes} />
      </Card>
      {view && <ProductModal productId={view} onClose={() => setView(null)} />}
    </>
  );
}

export default function Products() {
  return <Suspense><ProductsInner /></Suspense>;
}
