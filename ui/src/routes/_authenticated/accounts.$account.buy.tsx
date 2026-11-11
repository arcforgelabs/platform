import { createFileRoute } from '@tanstack/react-router'
import { BuyBox } from '@/features/onboarding/buy-box'

export const Route = createFileRoute('/_authenticated/accounts/$account/buy')({
  component: function Buy() {
    const { account } = Route.useParams()
    return <BuyBox account={account} />
  },
})
