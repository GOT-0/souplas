import { AccountFrame, AccountNotice } from '../account-ui'
import { confirmEmailChange } from '../actions'
import { TokenField } from '../token-field'

export default function ConfirmEmailChangePage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return <AccountFrame eyebrow="Sécurité du compte" title="Confirmez votre nouvelle adresse." description="Le lien reçu à votre nouvelle adresse est valable pendant 24 heures. Sa confirmation fermera vos sessions actives.">
    <AccountNotice searchParams={searchParams} />
    <form action={confirmEmailChange} className="stack-form">
      <TokenField label="Jeton de confirmation" />
      <button type="submit" className="primary-button">Confirmer mon adresse</button>
    </form>
  </AccountFrame>
}
