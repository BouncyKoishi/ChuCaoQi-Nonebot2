// 与后端 core/services/warehouse_service.py 的 USER_NAME_MAX_LENGTH 保持一致。
export const USER_NAME_MAX_LENGTH = 18

/**
 * 与后端一致：去除首尾空白后按 Unicode 码点计数，而不是按 UTF-16 编码单元计数。
 */
export function getUserNameLength(value: string): number {
  return Array.from(value.trim()).length
}

export function validateUserName(value: string): string | null {
  if (!value.trim()) {
    return '名字不能为空'
  }
  if (getUserNameLength(value) > USER_NAME_MAX_LENGTH) {
    return `名字最多${USER_NAME_MAX_LENGTH}个字`
  }
  return null
}
