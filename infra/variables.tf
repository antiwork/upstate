variable "region" { default = "us-east-1" }
variable "prefix" { default = "upstate" }
variable "image" {
  description = "ECR image built from this repo, including mote and the agent home"
  type        = string
}
variable "anthropic_api_key" {
  type      = string
  sensitive = true
}
variable "db_password" {
  type      = string
  sensitive = true
}
variable "db_instance_class" { default = "db.t4g.micro" }
variable "web_desired_count" { default = 1 }
