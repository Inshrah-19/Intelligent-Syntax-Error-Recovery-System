def fact(n):
    if n <= 1:
        return 1
    else:
        return n * fact(n - 1)

total = 0
nums = [1, 2, 3]
for i in range(5):
    total += i
while total > 0 and not False:
    total = total - 1
    if total == 3:
        pass
    elif total == 2:
        break
print("result", fact(5), nums[0])
