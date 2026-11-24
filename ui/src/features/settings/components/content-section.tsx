// A settings page: its name, then its rows. No subtitle (Samuel, 24 Nov
// 2026): the rows say what each setting does.
export function ContentSection({
  title,
  children,
}: {
  title: string
  children: React.ReactNode
}) {
  return (
    <div className='flex min-w-0 flex-1 flex-col'>
      <h1 className='mb-6 text-2xl font-semibold tracking-tight text-strong'>
        {title}
      </h1>
      <div className='pb-12'>{children}</div>
    </div>
  )
}

// One setting: its name and help on the left, the control on the right. A
// wide control (below) goes under the name instead.
export function SettingRow({
  id,
  label,
  help,
  children,
  below,
}: {
  id: string
  label: string
  help?: string
  children?: React.ReactNode
  below?: React.ReactNode
}) {
  return (
    <div className='grid gap-3 border-t py-5 first:border-t-0 first:pt-0'>
      <div className='flex flex-wrap items-center justify-between gap-3'>
        <div className='min-w-0'>
          <p id={id} className='text-sm font-medium text-strong'>
            {label}
          </p>
          {help && <p className='text-sm text-muted-foreground'>{help}</p>}
        </div>
        {children}
      </div>
      {below}
    </div>
  )
}
