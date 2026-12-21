#include <errno.h>
#include <sys/mman.h>
#include <unistd.h>

static int map_region(U4 address, size_t length)
{
    size_t page = (size_t)sysconf(_SC_PAGESIZE);
    size_t start = address & ~(page - 1);
    return mprotect(mem + start, address - start + length, PROT_READ | PROT_WRITE) == 0;
}

static int map_control_image(U4 address, size_t length)
{
    const size_t size = (size_t)UINT32_MAX + 1;
    mem = mmap(NULL, size, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (mem == MAP_FAILED) {
        mem = NULL;
        return 0;
    }
    if (map_region(address, length)) {
        size_t i = 0, count = sizeof(image_data) / sizeof(*image_data);
        for (; i < count; ++i) {
            U4 address = image_data[i].address;
            size_t bytes = sizeof(image_data[i].bytes);
            if (!map_region(address, bytes))
                break;
            memcpy(mem + address, image_data[i].bytes, bytes);
        }
        if (i == count)
            return 1;
    }
    int error = errno;
    munmap(mem, size);
    mem = NULL;
    errno = error;
    return 0;
}
