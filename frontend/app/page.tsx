import { Suspense } from "react";

import { Mission } from "@/components/mission/mission";

export default function MissionPage() {
  // Suspense is required because Mission reads the URL's query string.
  return (
    <Suspense>
      <Mission />
    </Suspense>
  );
}
