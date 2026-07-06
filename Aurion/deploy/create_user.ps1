param(
  [string]$Workdir = ".\studio_work",
  [string]$UserId = "user",
  [string]$Password = "password",
  [string]$Role = "user"
)

python -m studio.auth_cli $Workdir create-user --user-id $UserId --password $Password --role $Role
