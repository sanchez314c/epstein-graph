"use client";

import PersonPage from "@/app/person/[slug]/page";

// Org uses same component shape as person
export default function OrgPage() {
  return <PersonPage />;
}
