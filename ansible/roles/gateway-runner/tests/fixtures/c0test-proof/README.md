# Historical proof input

`plan.tftest.hcl` retains the exact test bytes from main `4f2c49cc41af81dd45162b7c041dd3ecb7111d84`.
Its SHA-256 is `342f870cd2de736afd2b50cac37126ed9dd57f67c6bf7e38912fccfdd513b34c`.
The unchanged production manifest binds these bytes.
The proof suite uses this file only for historical positive cases.
The retirement source and current test bytes must still fail that manifest.
This fixture grants no live reset authority.
