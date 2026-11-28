output "ecr_repository" { value = aws_ecr_repository.app.repository_url }
output "database_host" { value = aws_db_instance.pg.address }
output "cluster" { value = aws_ecs_cluster.this.name }
output "web_task_definition" { value = aws_ecs_task_definition.web.arn }
output "web_public_ip_command" {
  description = "The demo service has no load balancer: find its public IP with this, then open :8080"
  value       = "aws ecs list-tasks --cluster ${aws_ecs_cluster.this.name} --service-name ${aws_ecs_service.web.name} --query 'taskArns[0]' --output text | xargs -I{} aws ecs describe-tasks --cluster ${aws_ecs_cluster.this.name} --tasks {} --query 'tasks[0].attachments[0].details[?name==`networkInterfaceId`].value' --output text | xargs -I{} aws ec2 describe-network-interfaces --network-interface-ids {} --query 'NetworkInterfaces[0].Association.PublicIp' --output text"
}
